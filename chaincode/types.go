package main

// MetricRecord is the on-chain state model defined in Section 4.7.1 of the
// thesis. Every committed reputation entry is serialised as one MetricRecord
// JSON document in the CouchDB-backed ledger state.
//
// The RecordID is a composite of developerID and the transaction timestamp,
// which lets QueryDeveloperHistory perform a chronological range scan over all
// records belonging to a single developer (Section 4.7.2).
type MetricRecord struct {
	RecordID        string  `json:"recordID"`        // developerID + ":" + timestamp
	DeveloperID     string  `json:"developerID"`     // enrolment identity of the submitter
	ProjectName     string  `json:"projectName"`     // human-readable project label
	CommitRef       string  `json:"commitRef"`       // git commit / tag (traceability, not integrity)
	ContentHash     string  `json:"contentHash"`     // SHA-256 of sorted source files (integrity)
	AnalyzerHash    string  `json:"analyzerHash"`    // SHA-256 of the analysis script (algorithm integrity)
	AvgCC           float64 `json:"avgCC"`           // average Cyclomatic Complexity per function
	NumFunctions    int     `json:"numFunctions"`    // number of functions/methods analysed
	TotalSLOC       int     `json:"totalSLOC"`       // Source Lines of Code
	TotalLLOC       int     `json:"totalLLOC"`       // Logical Lines of Code
	AvgCBO          float64 `json:"avgCBO"`          // average Coupling Between Objects per class
	NumClasses      int     `json:"numClasses"`      // number of classes analysed
	CCSubscale      int     `json:"ccSubscale"`      // ACC subscale score (25/50/75/100)
	CBOSubscale     int     `json:"cboSubscale"`     // ACBO subscale score (25/50/75/100)
	ReputationScore float64 `json:"reputationScore"` // composite score on the 0-100 scale
	AnalysisTool    string  `json:"analysisTool"`    // name and version of the analysis tool
	Timestamp       string  `json:"timestamp"`       // ISO 8601 UTC timestamp of submission
}
