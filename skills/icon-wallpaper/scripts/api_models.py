"""Text-to-image REST contracts. Only documented single-image presets are exposed."""
import base64
import re

RATIOS = ("16:9", "3:2", "4:3", "1:1", "3:4", "2:3", "9:16")
SIZES = ("1K", "2K", "4K")
OPENAI_SIZES = ("1536x1024", "1024x1024", "1024x1536")
SEEDREAM = "bytedance/seedream/v5.0/pro/text-to-image"

# Keep the service, secret name, HTTPS origin and accepted model IDs together.
PROVIDERS = {
    "openai": ("OpenAI API", "OPENAI_API_KEY", "https://api.openai.com", {
        "gpt-image-2": OPENAI_SIZES,
        "gpt-image-2.6-flare": OPENAI_SIZES,
    }),
    "gemini": ("Gemini API", "GEMINI_API_KEY", "https://generativelanguage.googleapis.com", {
        "gemini-nano-banana-3": SIZES,
    }),
    "runway": ("Runway API", "RUNWAYML_API_SECRET", "https://api.dev.runwayml.com", {
        "gen4_image": ("1360x768", "1920x1080", "1080x1920", "1024x1024"),
        "seedream5.5": ("1424x800", "2048x1152", "2816x1584", "3840x2160"),
        "gemini_image3.1_flash": ("1344x768", "2752x1536", "1536x2752"),
    }),
    "higgsfield": ("Higgsfield API", "HIGGSFIELD_API_KEY", "https://api.higgsfield.ai", {
        SEEDREAM: ("1K", "1.5K", "2K"),
    }),
    "elevenlabs": ("ElevenLabs API", "ELEVENLABS_API_KEY", "https://api.elevenlabs.io", {
        "gemini-3-pro-image": SIZES,
    }),
}
POLL = {
    "runway": "/v1/tasks/{id}",
    "higgsfield": "/requests/{id}/status",
    "elevenlabs": "/v1/flows/image/{id}",
}


def headers(api, key):
    if api == "gemini":
        return {"x-goog-api-key": key, "Api-Revision": "2026-05-20"}
    if api == "elevenlabs":
        return {"xi-api-key": key}
    if api == "higgsfield":
        return {"Authorization": "Key " + key}
    auth = {"Authorization": "Bearer " + key}
    if api == "runway":
        auth["X-Runway-Version"] = "2024-11-06"
    return auth


def request(route, prompt):
    api = route.get("api")
    if api not in PROVIDERS:
        raise ValueError("Select an explicit direct API route.")
    name, _, _, models = PROVIDERS[api]
    model, size = route["model"], route["resolution"]
    if route["provider"] != name or model not in models or size not in models[model]:
        raise ValueError("Invalid provider, model or resolution. Check api.py list.")
    if route.get("references") or route.get("settings"):
        raise ValueError("Direct calls support text and listed presets only.")
    ratio = route.get("ratio")
    if api in ("gemini", "higgsfield", "elevenlabs"):
        if ratio not in RATIOS:
            raise ValueError("Choose a supported aspect ratio for this API.")
    elif ratio is not None:
        raise ValueError("For this API the pixel dimensions determine the ratio.")
    if api == "openai":
        return "/v1/images/generations", {"model": model, "prompt": prompt, "n": 1, "size": size}
    if api == "gemini":
        return "/v1beta/interactions", {
            "model": model, "input": [{"type": "text", "text": prompt}],
            "response_format": {"type": "image", "mime_type": "image/png",
                                "aspect_ratio": ratio, "image_size": size},
        }
    if api == "runway":
        if model == "gen4_image" and len(prompt.encode("utf-16-le")) > 2000:
            raise ValueError("Shorten the Gen-4 prompt to 1000 UTF-16 code units.")
        return "/v1/text_to_image", {"model": model, "promptText": prompt,
                                     "ratio": size.replace("x", ":")}
    if api == "higgsfield":
        return "/" + model, {"prompt": prompt, "aspect_ratio": ratio, "resolution": size.lower()}
    return "/v1/flows/image", {"model_id": model, "prompt": prompt,
                               "aspect_ratio": ratio, "resolution": size}


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,200}", value):
        raise ValueError("Missing or invalid job ID.")
    return value


def inline_image(api, result):
    if api == "openai":
        data = [item["b64_json"] for item in result["data"]]
    else:
        data = [part["data"] for step in result["steps"] if step["type"] == "model_output"
                for part in step["content"] if part["type"] == "image"]
    if len(data) != 1:
        raise ValueError("Expected one image. Check the existing generation.")
    return base64.b64decode(data[0], validate=True)


def outcome(api, result):
    status = result["status"].lower()
    if status in ("failed", "canceled", "cancelled", "nsfw", "rejected"):
        return "failed", None
    if status in ("succeeded", "completed"):
        if api == "runway":
            urls = result["output"]
        elif api == "higgsfield":
            urls = [item["url"] for item in result["images"]]
        else:
            urls = [result["content_url"]]
        if len(urls) != 1:
            raise ValueError("Expected one result.")
        return "ready", urls[0]
    if status in ("queued", "pending", "processing", "running", "generating",
                  "in_progress", "throttled", "starting", "submitted"):
        return "waiting", None
    raise ValueError("Unrecognized provider status. Check the existing job.")
