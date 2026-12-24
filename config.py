"""All settings of the project in one place."""

from pathlib import Path

# Paths
PROJECT_DIR = Path(__file__).parent
ENV_FILE = PROJECT_DIR / ".env"
ARTICLES_DIR = PROJECT_DIR / "articles"
STATE_FILE = PROJECT_DIR / "state.json"  # article id -> hash of the uploaded version

# Zendesk Help Center
ZENDESK_API_URL = "https://support.optisigns.com/api/v2/help_center/en-us/articles.json"
ZENDESK_PAGE_SIZE = 100  # the maximum Zendesk allows
ZENDESK_TIMEOUT_SECONDS = 30

# Markdown conversion
UNWANTED_TAGS = ["script", "style", "noscript", "nav", "header", "footer", "aside", "form"]
HEADING_TAGS = ["h1", "h2", "h3", "h4", "h5", "h6"]
MAX_SLUG_LENGTH = 80
ARTICLE_URL_LABEL = "Article URL:"  # the system prompt asks the bot to cite these lines

# Gemini
CHAT_MODELS = ["gemini-3.5-flash-lite", "gemini-3.6-flash"]  # the next one is the fallback
EMBEDDING_MODEL = "models/gemini-embedding-2"
STORE_NAME = "optibot-mini-docs"
GEMINI_MAX_ATTEMPTS = 5

# Chunking: 400 tokens is about one section of an article (a heading and its steps), so a
# search result stays focused. The overlap keeps a step on a chunk border readable.
MAX_TOKENS_PER_CHUNK = 400
MAX_OVERLAP_TOKENS = 50
CHARS_PER_TOKEN = 4  # rough average for English text

# Upload
PARALLEL_UPLOADS = 10
DOCUMENTS_PAGE_SIZE = 20  # the maximum Gemini allows
UPLOAD_POLL_SECONDS = 2
UPLOAD_TIMEOUT_SECONDS = 300
MAX_DELETE_RATIO = 0.1  # refuse to delete more of the store than this in one run

# Metadata saved with every document in the store
META_ARTICLE_ID = "article_id"
META_ARTICLE_URL = "article_url"
META_CONTENT_HASH = "content_hash"

# Bot
DEFAULT_QUESTION = "How do I add a YouTube video?"
MAX_CITATIONS = 3
ANSWER_TIMEOUT_SECONDS = 45  # per model: a busy model may need 40 seconds, or never answer
ANSWER_ROUNDS = 2  # how often to go through the list of models
SYSTEM_PROMPT = """You are OptiBot, the customer-support bot for OptiSigns.com.
• Tone: helpful, factual, concise.
• Only answer using the uploaded docs.
• Max 5 bullet points; else link to the doc.
• Cite up to 3 "Article URL:" lines per reply."""
