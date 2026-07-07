package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"math"
	"os"
	"os/exec"
	"path/filepath"
	"sort"
	"strings"
)

// objectType is the prefix used for every MetricRecord composite key.
const objectType = "MetricRecord"

// analysisTool is the human-readable version string recorded on the ledger and
// described in Section 6.6.4. It mirrors the off-chain analyser (analyze.py).
const analysisTool = "radon 6.0.1 + custom-cbo-ast"

// FetchRepo clones repoURL at commitRef into destDir. It follows the procedure
// described in Section 5.3.2 step 2: a shallow clone of the requested reference
// (tag or branch) with a fallback to a full clone plus an explicit checkout for
// references that a shallow clone cannot resolve (for example a bare commit SHA).
func FetchRepo(repoURL, commitRef, destDir string) error {
	shallow := exec.Command("git", "clone", "--depth", "1", "--branch", commitRef, repoURL, destDir)
	if out, err := shallow.CombinedOutput(); err == nil {
		return nil
	} else {
		// Clean a possible partial clone before the fallback attempt.
		_ = os.RemoveAll(destDir)
		_ = out
	}

	if out, err := exec.Command("git", "clone", repoURL, destDir).CombinedOutput(); err != nil {
		return fmt.Errorf("git clone failed: %s", strings.TrimSpace(string(out)))
	}
	checkout := exec.Command("git", "checkout", commitRef)
	checkout.Dir = destDir
	if out, err := checkout.CombinedOutput(); err != nil {
		return fmt.Errorf("git checkout %s failed: %s", commitRef, strings.TrimSpace(string(out)))
	}
	return nil
}

// ComputeContentHash implements the canonical sorted-concatenation procedure of
// Section 4.3.1: enumerate every .py file, sort the relative paths in ascending
// lexicographic order, concatenate the raw bytes with no separators, and return
// the SHA-256 hex digest together with the number of files hashed.
func ComputeContentHash(repoDir string) (string, int, error) {
	var pyFiles []string
	err := filepath.Walk(repoDir, func(path string, info os.FileInfo, walkErr error) error {
		if walkErr != nil {
			return walkErr
		}
		if !info.IsDir() && strings.HasSuffix(info.Name(), ".py") {
			rel, relErr := filepath.Rel(repoDir, path)
			if relErr != nil {
				return relErr
			}
			pyFiles = append(pyFiles, rel)
		}
		return nil
	})
	if err != nil {
		return "", 0, err
	}

	sort.Strings(pyFiles) // deterministic, byte-order on UTF-8 paths

	hasher := sha256.New()
	for _, rel := range pyFiles {
		fh, openErr := os.Open(filepath.Join(repoDir, rel))
		if openErr != nil {
			return "", 0, openErr
		}
		if _, copyErr := io.Copy(hasher, fh); copyErr != nil {
			fh.Close()
			return "", 0, copyErr
		}
		fh.Close()
	}
	return hex.EncodeToString(hasher.Sum(nil)), len(pyFiles), nil
}

// AnalysisResult holds the metric values produced by RunAnalysis before scoring.
type AnalysisResult struct {
	AvgCC        float64
	NumFunctions int
	TotalSLOC    int
	TotalLLOC    int
	AvgCBO       float64
	NumClasses   int
}

// ccBlock mirrors one entry of `radon cc --json`. A class block carries its own
// complexity and a nested list of method blocks.
type ccBlock struct {
	Type       string    `json:"type"`
	Complexity int       `json:"complexity"`
	Methods    []ccBlock `json:"methods"`
}

// rawStats mirrors one entry of `radon raw --json`.
type rawStats struct {
	SLOC int `json:"sloc"`
	LLOC int `json:"lloc"`
}

// cboStats mirrors the JSON emitted by the custom CBO traversal script (cbo.py).
type cboStats struct {
	AvgCBO     float64 `json:"avg_cbo"`
	NumClasses int     `json:"num_classes"`
}

// RunAnalysis invokes the deterministic analysis tools described in Section
// 5.3.2 step 4 as subprocess calls and parses their JSON output:
//
//	radon cc  --json <dir>   -> Average Cyclomatic Complexity per function
//	radon raw --json <dir>   -> total Source Lines of Code / Logical Lines
//	python3 cbo.py    <dir>  -> Average Coupling Between Objects per class
//
// Because all three tools derive their results purely from the source AST, two
// honest peers running the same tool versions on the same files produce
// identical AnalysisResult values (the determinism property of Section 4.4.3).
func RunAnalysis(repoDir, cboScript string) (AnalysisResult, error) {
	var res AnalysisResult

	// --- Cyclomatic Complexity -------------------------------------------------
	ccOut, err := exec.Command("radon", "cc", "--json", repoDir).Output()
	if err != nil {
		return res, fmt.Errorf("radon cc execution failed: %w", err)
	}
	var ccPerFile map[string]json.RawMessage
	if err := json.Unmarshal(ccOut, &ccPerFile); err != nil {
		return res, fmt.Errorf("parsing radon cc output: %w", err)
	}

	var ccSum, ccCount int
	for _, raw := range ccPerFile {
		var blocks []ccBlock
		if err := json.Unmarshal(raw, &blocks); err != nil {
			continue // skip files radon reported as parse errors
		}
		for _, b := range blocks {
			ccSum, ccCount = accumulateCC(b, ccSum, ccCount)
		}
	}
	if ccCount == 0 {
		return res, fmt.Errorf("no analysable Python functions found in repository")
	}
	res.NumFunctions = ccCount
	res.AvgCC = round2(float64(ccSum) / float64(ccCount))

	// --- Source Lines of Code --------------------------------------------------
	rawOut, err := exec.Command("radon", "raw", "--json", repoDir).Output()
	if err != nil {
		return res, fmt.Errorf("radon raw execution failed: %w", err)
	}
	var rawPerFile map[string]json.RawMessage
	if err := json.Unmarshal(rawOut, &rawPerFile); err != nil {
		return res, fmt.Errorf("parsing radon raw output: %w", err)
	}
	for _, raw := range rawPerFile {
		var stats rawStats
		if err := json.Unmarshal(raw, &stats); err != nil {
			continue
		}
		res.TotalSLOC += stats.SLOC
		res.TotalLLOC += stats.LLOC
	}

	// --- Coupling Between Objects ----------------------------------------------
	cboOut, err := exec.Command("python3", cboScript, repoDir).Output()
	if err != nil {
		return res, fmt.Errorf("CBO script execution failed: %w", err)
	}
	var cbo cboStats
	if err := json.Unmarshal(cboOut, &cbo); err != nil {
		return res, fmt.Errorf("parsing CBO output: %w", err)
	}
	res.AvgCBO = round2(cbo.AvgCBO)
	res.NumClasses = cbo.NumClasses

	return res, nil
}

// accumulateCC walks a cc block, adding the complexity of every function and
// method (recursing into class method lists) to the running total.
func accumulateCC(b ccBlock, sum, count int) (int, int) {
	switch b.Type {
	case "function", "method":
		sum += b.Complexity
		count++
	}
	for _, m := range b.Methods {
		sum, count = accumulateCC(m, sum, count)
	}
	return sum, count
}

// ccSubscale maps Average Cyclomatic Complexity to a 0-100 subscale using the
// stepped thresholds of Section 4.5.3.
func ccSubscale(avgCC float64) int {
	switch {
	case avgCC <= 5:
		return 100
	case avgCC <= 10:
		return 75
	case avgCC <= 15:
		return 50
	default:
		return 25
	}
}

// cboSubscale maps Average Coupling Between Objects to a 0-100 subscale.
func cboSubscale(avgCBO float64) int {
	switch {
	case avgCBO <= 5:
		return 100
	case avgCBO <= 10:
		return 75
	case avgCBO <= 15:
		return 50
	default:
		return 25
	}
}

// ComputeScores applies the scoring model of Section 4.5.3, returning the two
// subscale scores and their arithmetic mean (the composite reputation score).
func ComputeScores(avgCC, avgCBO float64) (ccSub, cboSub int, score float64) {
	ccSub = ccSubscale(avgCC)
	cboSub = cboSubscale(avgCBO)
	score = round1(float64(ccSub+cboSub) / 2.0)
	return
}

func round2(v float64) float64 { return math.Round(v*100) / 100 }
func round1(v float64) float64 { return math.Round(v*10) / 10 }
