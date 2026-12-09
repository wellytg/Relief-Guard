import os
import threading
import time
import datetime

_lock = threading.Lock()
_state = {"outcome": None, "checked_at": None, "running": False, "backend": None}
_started = False

OK = "OK"
KEY_MISSING = "key missing"
KEY_INVALID = "key invalid"
NOT_FOUND = "project or model not found"
UNREACHABLE = "unreachable or timeout"
QUOTA = "quota"
ERROR = "error"
NOT_USED = "not used"
TIMEOUT_SECONDS = 20
MODEL_ID = "ibm/granite-4-h-small"

def classify_error(exc) -> str:
    code = getattr(exc, "status_code", None) or getattr(getattr(exc, "response", None), "status_code", None)
    text = str(exc).lower()
    if (code in (401, 403) or
        any(sub in text for sub in ("401", "403", "unauthorized", "forbidden", "invalid api key", "api key could not be found", "iam token"))):
        return KEY_INVALID
    if (code == 429 or
        any(sub in text for sub in ("429", "quota", "limit exceeded", "too many requests", "rate limit"))):
        return QUOTA
    if (code == 404 or
        any(sub in text for sub in ("404", "not found", "does not exist", "model_not_supported", "not supported", "not associated", "no associated"))):
        return NOT_FOUND
    if (isinstance(exc, TimeoutError) or
        any(sub in text for sub in ("timed out", "timeout", "connection", "max retries", "name resolution", "unreachable"))):
        return UNREACHABLE
    return ERROR

def _tiny_call() -> None:
    from ibm_watsonx_ai import APIClient, Credentials
    from ibm_watsonx_ai.foundation_models import ModelInference
    url = os.environ.get("WATSONX_URL", "https://us-south.ml.cloud.ibm.com")
    client = APIClient(Credentials(url=url, api_key=os.environ["WATSONX_API_KEY"]))
    model = ModelInference(model_id=MODEL_ID, api_client=client, project_id=os.environ["WATSONX_PROJECT_ID"])
    model.generate_text(prompt="Reply OK.", params={"max_new_tokens": 3})

def run_check(call=None, timeout=TIMEOUT_SECONDS) -> dict:
    from core import gate2_model
    backend = gate2_model._get_backend()
    if backend != "watsonx":
        outcome = NOT_USED
    elif not os.environ.get("WATSONX_API_KEY") or not os.environ.get("WATSONX_PROJECT_ID"):
        outcome = KEY_MISSING
    else:
        excs = []
        def worker():
            try:
                (call or _tiny_call)()
            except Exception as e:
                excs.append(e)
        thread = threading.Thread(target=worker)
        thread.daemon = True
        thread.start()
        thread.join(timeout)
        if thread.is_alive():
            outcome = UNREACHABLE
        elif excs:
            outcome = classify_error(excs[0])
        else:
            outcome = OK
    with _lock:
        _state.update({
            "outcome": outcome,
            "backend": backend,
            "checked_at": datetime.datetime.now(),
            "running": False
        })
    print(f"[ReliefGuard] watsonx self-check: {label()}", flush=True)
    return get_state()

def start_background_check(call=None) -> bool:
    global _started
    with _lock:
        if _started:
            return False
        _started = True
        _state["running"] = True
    def background():
        run_check(call)
        with _lock:
            _state["running"] = False
    thread = threading.Thread(target=background)
    thread.daemon = True
    thread.start()
    return True

def get_state() -> dict:
    with _lock:
        state = _state.copy()
        if state["checked_at"]:
            state["checked_at"] = state["checked_at"].strftime("%H:%M")
        return state

def label() -> str:
    s = get_state()
    if s["outcome"] is None:
        return "watsonx checking…" if s["running"] else "watsonx not checked"
    if s["outcome"] == OK:
        return f"watsonx OK, checked {s['checked_at']}"
    if s["outcome"] == NOT_USED:
        return "watsonx not used"
    return f"watsonx FAILED, {s['outcome']} (checked {s['checked_at']})"

def _reset_for_tests() -> None:
    global _started
    with _lock:
        _state.update({"outcome": None, "checked_at": None, "running": False, "backend": None})
        _started = False
