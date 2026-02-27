import os

from dotenv import load_dotenv

load_dotenv()

# LangSmith 설정
LANGSMITH_API_KEY = os.getenv("LANGSMITH_API_KEY", "")
LANGSMITH_PROJECT = os.getenv("LANGSMITH_PROJECT", "secure-autoagent-proxy-zt")
LANGSMITH_TRACING = bool(LANGSMITH_API_KEY)

if LANGSMITH_TRACING:
    os.environ.setdefault("LANGSMITH_TRACING", "true")
    os.environ.setdefault("LANGSMITH_PROJECT", LANGSMITH_PROJECT)

# LLM 설정
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini")
LLM_ENABLED = bool(OPENAI_API_KEY)

# traceable 데코레이터
if LANGSMITH_TRACING:
    from langsmith import traceable
else:
    def traceable(*args, **kwargs):
        def decorator(fn):
            return fn
        if args and callable(args[0]):
            return args[0]
        return decorator

# 프록시 포트 설정
PROXY_GATEWAY_PORT = int(os.getenv("PROXY_GATEWAY_PORT", "8300"))
PROXY_GATEWAY_URL = os.getenv("PROXY_GATEWAY_URL", f"http://localhost:{PROXY_GATEWAY_PORT}")
MCP_GATEWAY_URL = f"{PROXY_GATEWAY_URL}/mcp"

REQUESTER_PROXY_PORT = int(os.getenv("REQUESTER_PROXY_PORT", "8301"))
REQUESTER_PROXY_URL = os.getenv("REQUESTER_PROXY_URL", f"http://localhost:{REQUESTER_PROXY_PORT}")

APPROVER_PROXY_PORT = int(os.getenv("APPROVER_PROXY_PORT", "8302"))
APPROVER_PROXY_URL = os.getenv("APPROVER_PROXY_URL", f"http://localhost:{APPROVER_PROXY_PORT}")

VENDOR_PROXY_PORT = int(os.getenv("VENDOR_PROXY_PORT", "8303"))
VENDOR_PROXY_URL = os.getenv("VENDOR_PROXY_URL", f"http://localhost:{VENDOR_PROXY_PORT}")

SUPERVISOR_PROXY_PORT = int(os.getenv("SUPERVISOR_PROXY_PORT", "8304"))

# 비즈니스 로직 설정
APPROVAL_QTY_LIMIT = int(os.getenv("APPROVAL_QTY_LIMIT", "10"))
VENDOR_UNIT_PRICE = int(os.getenv("VENDOR_UNIT_PRICE", "1200"))
ELECTRONICS_THRESHOLD = int(os.getenv("ELECTRONICS_THRESHOLD", "2000"))
