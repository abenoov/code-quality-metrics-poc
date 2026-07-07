package main

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"time"

	"github.com/hyperledger/fabric-contract-api-go/contractapi"
)

// SmartContract implements the evidence-based reputation ChainCode described in
// Section 4.7. It exposes one write function (SubmitMetrics) and four read
// functions (QueryDeveloperHistory, QueryByMetricRange, GetRecord,
// VerifyContentHash).
type SmartContract struct {
	contractapi.Contract
}

// cboScriptPath returns the location of the custom CBO traversal script. The
// script is shipped inside the ChainCode package, so it resolves relative to
// the running ChainCode binary inside the peer container.
func cboScriptPath() string {
	if p := os.Getenv("CBO_SCRIPT"); p != "" {
		return p
	}
	if exe, err := os.Executable(); err == nil {
		candidate := filepath.Join(filepath.Dir(exe), "cbo.py")
		if _, statErr := os.Stat(candidate); statErr == nil {
			return candidate
		}
	}
	return "cbo.py"
}

// analyzerScriptPath returns the location of the reference analysis script
// (analyze.py) installed alongside the ChainCode. Its SHA-256 digest is the
// analyzer hash the peer verifies against the client-submitted value in
// SubmitMetrics (Sections 4.3.4, 5.2.4).
func analyzerScriptPath() string {
	if p := os.Getenv("ANALYZER_SCRIPT"); p != "" {
		return p
	}
	if exe, err := os.Executable(); err == nil {
		candidate := filepath.Join(filepath.Dir(exe), "analyze.py")
		if _, statErr := os.Stat(candidate); statErr == nil {
			return candidate
		}
	}
	return "analyze.py"
}

// SubmitMetrics is the primary write operation (Sections 4.7.2 and 5.3.2).
//
// Crucially, the function accepts NO pre-computed metric values: every peer that
// endorses the proposal fetches the source code itself, recomputes the content
// hash and the metrics, and constructs the MetricRecord independently. Fabric's
// Execute-Order-Validate cycle then compares the read-write sets, so a record is
// committed only if both endorsing peers produced byte-identical results. This
// is the multi-party endorsement defence against fabricated metrics (Section
// 4.4.2). The analyzerHash is supplied by the client and identifies the version
// of the analysis algorithm used; each peer verifies it against the SHA-256 of
// its own locally installed analysis script before doing any work, so a version
// mismatch in the analysis tooling fails endorsement (Sections 4.3.4, 5.2.4).
func (s *SmartContract) SubmitMetrics(
	ctx contractapi.TransactionContextInterface,
	repoURL string,
	commitRef string,
	developerID string,
	projectName string,
	analyzerHash string,
) (*MetricRecord, error) {

	if repoURL == "" || commitRef == "" || developerID == "" {
		return nil, fmt.Errorf("repoURL, commitRef and developerID are required")
	}

	// 0. Algorithm-integrity check (Sections 4.3.4, 5.2.4). The peer recomputes
	//    the SHA-256 of its own locally installed analysis script and rejects the
	//    proposal if it does not match the analyzerHash supplied by the client.
	//    A version mismatch in the installed analysis tooling therefore fails
	//    endorsement before any repository is fetched or record constructed.
	localAnalyzerHash, err := HashFile(analyzerScriptPath())
	if err != nil {
		return nil, fmt.Errorf("reading local analyzer script: %w", err)
	}
	if analyzerHash != localAnalyzerHash {
		return nil, fmt.Errorf("analyzer hash mismatch: proposal has %q, peer computed %q", analyzerHash, localAnalyzerHash)
	}

	// 1. Fetch the source code into a temporary directory inside the peer.
	workDir, err := os.MkdirTemp("", "reputation-analysis-")
	if err != nil {
		return nil, fmt.Errorf("creating work directory: %w", err)
	}
	defer os.RemoveAll(workDir) // step 7: cleanup
	repoDir := filepath.Join(workDir, "repo")

	if err := FetchRepo(repoURL, commitRef, repoDir); err != nil {
		return nil, fmt.Errorf("repository fetch failed: %w", err)
	}

	// 2. Content hash over the canonical sorted concatenation of .py files.
	contentHash, _, err := ComputeContentHash(repoDir)
	if err != nil {
		return nil, fmt.Errorf("content hash computation failed: %w", err)
	}

	// 3. Deterministic metric computation via the analysis subprocesses.
	metrics, err := RunAnalysis(repoDir, cboScriptPath())
	if err != nil {
		return nil, fmt.Errorf("analysis failed: %w", err)
	}

	// 4. Scoring model (Section 4.5.3).
	ccSub, cboSub, score := ComputeScores(metrics.AvgCC, metrics.AvgCBO)

	// 5. Deterministic timestamp. GetTxTimestamp is set by the client in the
	//    proposal and is therefore identical across all endorsing peers, which
	//    keeps the resulting MetricRecord identical for endorsement matching.
	txTime, err := ctx.GetStub().GetTxTimestamp()
	if err != nil {
		return nil, fmt.Errorf("reading transaction timestamp: %w", err)
	}
	timestamp := time.Unix(txTime.Seconds, int64(txTime.Nanos)).UTC().Format(time.RFC3339)

	recordID := developerID + ":" + timestamp
	record := MetricRecord{
		RecordID:        recordID,
		DeveloperID:     developerID,
		ProjectName:     projectName,
		CommitRef:       commitRef,
		ContentHash:     contentHash,
		AnalyzerHash:    analyzerHash,
		AvgCC:           metrics.AvgCC,
		NumFunctions:    metrics.NumFunctions,
		TotalSLOC:       metrics.TotalSLOC,
		TotalLLOC:       metrics.TotalLLOC,
		AvgCBO:          metrics.AvgCBO,
		NumClasses:      metrics.NumClasses,
		CCSubscale:      ccSub,
		CBOSubscale:     cboSub,
		ReputationScore: score,
		AnalysisTool:    analysisTool,
		Timestamp:       timestamp,
	}

	// 6. Persist under a composite key (developerID, timestamp).
	compositeKey, err := ctx.GetStub().CreateCompositeKey(objectType, []string{developerID, timestamp})
	if err != nil {
		return nil, fmt.Errorf("creating composite key: %w", err)
	}
	recordJSON, err := json.Marshal(record)
	if err != nil {
		return nil, fmt.Errorf("serialising record: %w", err)
	}
	if err := ctx.GetStub().PutState(compositeKey, recordJSON); err != nil {
		return nil, fmt.Errorf("writing to ledger state: %w", err)
	}

	return &record, nil
}

// QueryDeveloperHistory returns every MetricRecord for developerID, in
// chronological order, using a composite-key range scan (Section 4.7.2).
func (s *SmartContract) QueryDeveloperHistory(
	ctx contractapi.TransactionContextInterface,
	developerID string,
) ([]*MetricRecord, error) {

	iterator, err := ctx.GetStub().GetStateByPartialCompositeKey(objectType, []string{developerID})
	if err != nil {
		return nil, fmt.Errorf("composite key range scan failed: %w", err)
	}
	defer iterator.Close()

	var records []*MetricRecord
	for iterator.HasNext() {
		kv, iterErr := iterator.Next()
		if iterErr != nil {
			return nil, iterErr
		}
		var record MetricRecord
		if err := json.Unmarshal(kv.Value, &record); err != nil {
			return nil, err
		}
		records = append(records, &record)
	}
	return records, nil
}

// QueryByMetricRange returns the MetricRecords that satisfy AvgCC <= maxCC,
// AvgCBO <= maxCBO and ReputationScore >= minScore. It issues a CouchDB selector
// query backed by the indexMetrics index (Sections 4.8 and 5.3.3).
func (s *SmartContract) QueryByMetricRange(
	ctx contractapi.TransactionContextInterface,
	maxCC float64,
	maxCBO float64,
	minScore float64,
) ([]*MetricRecord, error) {

	queryString := fmt.Sprintf(`{
		"selector": {
			"avgCC": { "$lte": %g },
			"avgCBO": { "$lte": %g },
			"reputationScore": { "$gte": %g }
		},
		"use_index": ["_design/indexMetrics", "indexMetrics"]
	}`, maxCC, maxCBO, minScore)

	iterator, err := ctx.GetStub().GetQueryResult(queryString)
	if err != nil {
		return nil, fmt.Errorf("CouchDB selector query failed: %w", err)
	}
	defer iterator.Close()

	var records []*MetricRecord
	for iterator.HasNext() {
		kv, iterErr := iterator.Next()
		if iterErr != nil {
			return nil, iterErr
		}
		var record MetricRecord
		if err := json.Unmarshal(kv.Value, &record); err != nil {
			return nil, err
		}
		records = append(records, &record)
	}
	return records, nil
}

// GetRecord returns a single MetricRecord identified by its recordID
// (Section 4.7.2). The record is located through a CouchDB selector on the
// recordID field, which avoids ambiguity in splitting the composite key.
func (s *SmartContract) GetRecord(
	ctx contractapi.TransactionContextInterface,
	recordID string,
) (*MetricRecord, error) {

	queryString := fmt.Sprintf(`{"selector":{"recordID":%q}}`, recordID)
	iterator, err := ctx.GetStub().GetQueryResult(queryString)
	if err != nil {
		return nil, fmt.Errorf("record lookup failed: %w", err)
	}
	defer iterator.Close()

	if !iterator.HasNext() {
		return nil, fmt.Errorf("record %s does not exist", recordID)
	}
	kv, err := iterator.Next()
	if err != nil {
		return nil, err
	}
	var record MetricRecord
	if err := json.Unmarshal(kv.Value, &record); err != nil {
		return nil, err
	}
	return &record, nil
}

// VerifyContentHash reports whether claimedHash matches the ContentHash stored
// in the record identified by recordID (Section 4.7.2). It lets an integrator
// confirm a hash they computed locally without retrieving the whole record.
func (s *SmartContract) VerifyContentHash(
	ctx contractapi.TransactionContextInterface,
	recordID string,
	claimedHash string,
) (bool, error) {

	record, err := s.GetRecord(ctx, recordID)
	if err != nil {
		return false, err
	}
	return record.ContentHash == claimedHash, nil
}
