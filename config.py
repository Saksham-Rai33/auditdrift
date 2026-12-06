START_YEAR = 2005
MAX_REQUESTS_PER_SECOND = 5
RETRIES = 3
RETRY_WAIT_SECONDS = 2
EVENT_ITEMS = {"4.01": "auditor_change", "4.02": "restatement"}

EMBEDDING_MODEL = "all-MiniLM-L6-v2"
CHUNK_WORDS = 200
MIN_PRIOR_YEARS = 3
Z_THRESHOLD = -1.5

EVENT_WINDOW_YEARS = 2
RANDOM_SEED = 42
BASELINE_TRIALS = 1000

GEMINI_MODEL = "gemini-3.5-flash-lite"
GEMINI_DELAY_SECONDS = 5
MAX_DIFF_CHARS = 6000

MIN_SECTION_CHARS = 800
AUDIT_MAX_CHARS = 20000
ICFR_MAX_CHARS = 60000
SAMPLE_CHARS = 700
AUDIT_HEADING_WINDOW = 700

ZSCORE_DDOF = 1

WINDOW_START_OFFSET = 0

CATEGORIES = ["new qualifying language", "softened certainty", "added risk caveat",
              "auditor change", "wording only"]
AUDITOR_NAMES = ["Ernst & Young", "KPMG", "Deloitte", "PricewaterhouseCoopers",
                 "Grant Thornton", "BDO"]
KEYWORD_RULES = {"substantial doubt": "new qualifying language",
                 "material weakness": "added risk caveat",
                 "except for": "softened certainty"}

APP_TITLE = "AuditDrift"
DIFF_ADDED_COLOR = "#c8f0c8"
DIFF_REMOVED_COLOR = "#f6c8c8"
FLAG_COLOR = "#d62728"
EVENT_COLOR = "#e08a00"
TEXT_PANEL_HEIGHT = 500
SECTION_LABELS = {"audit_text": "Auditor's report", "icfr_text": "Item 9A (internal controls)"}
GROUP_LABELS = {"event": "Event company", "control": "Control company"}
SCHEDULE_REPORT_WINDOW = 120
