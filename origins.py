"""Where models come from: the country of the company or lab that made each
model family in Ollama's library, matched on the model's name. A fine-tune of
another model is also marked with where its base model comes from, and counts
as made outside the US if that base does.

This is a best guess from names, kept by hand: it can be wrong or out of date,
and names it doesn't know are "unknown" (treated as made outside the US).
"""

COUNTRIES = {
    "US": ("United States", "🇺🇸"), "CN": ("China", "🇨🇳"), "FR": ("France", "🇫🇷"),
    "AE": ("United Arab Emirates", "🇦🇪"), "CA": ("Canada", "🇨🇦"), "KR": ("South Korea", "🇰🇷"),
    "SG": ("Singapore", "🇸🇬"), "DE": ("Germany", "🇩🇪"), "GB": ("United Kingdom", "🇬🇧"),
    "CH": ("Switzerland", "🇨🇭"),
}
UNKNOWN_FLAG = "🏳️"

# (name prefix, maker, maker's country, base model's country or None, base model)
# First match wins, so specific names come before their family's prefix.
_TABLE = [
    # Fine-tunes whose base model comes from elsewhere
    ("llama-pro", "Tencent ARC", "CN", None, None),
    ("llama2-chinese", "Llama Chinese community", "CN", "US", "Llama 2"),
    ("llava-llama3", "XTuner (Shanghai AI Lab)", "CN", "US", "Llama 3"),
    ("llava-phi3", "XTuner (Shanghai AI Lab)", "CN", "US", "Phi-3"),
    ("r1-1776", "Perplexity", "US", "CN", "DeepSeek-R1"),
    ("deepscaler", "Agentica", "US", "CN", "DeepSeek-R1 Distill Qwen"),
    ("deepcoder", "Agentica", "US", "CN", "DeepSeek-R1 Distill Qwen"),
    ("openthinker", "Open Thoughts", "US", "CN", "Qwen"),
    ("athene", "Nexusflow", "US", "CN", "Qwen"),
    ("cogito", "Deep Cogito", "US", "CN", "Llama and Qwen"),
    ("reader-lm", "Jina AI", "DE", "CN", "Qwen"),
    ("nous-hermes2-mixtral", "Nous Research", "US", "FR", "Mixtral"),
    ("nous-hermes2", "Nous Research", "US", "CN", "Yi"),
    ("nous-hermes", "Nous Research", "US", "US", "Llama"),
    ("openhermes", "Teknium", "US", "FR", "Mistral"),
    ("hermes", "Nous Research", "US", "US", "Llama"),
    ("dolphin-mixtral", "Cognitive Computations", "US", "FR", "Mixtral"),
    ("dolphin-mistral", "Cognitive Computations", "US", "FR", "Mistral"),
    ("tinydolphin", "Cognitive Computations", "US", "SG", "TinyLlama"),
    ("dolphin3", "Cognitive Computations", "US", "US", "Llama 3.1"),
    ("dolphin-llama3", "Cognitive Computations", "US", "US", "Llama 3"),
    ("dolphin-phi", "Cognitive Computations", "US", "US", "Phi-2"),
    ("dolphincoder", "Cognitive Computations", "US", "US", "StarCoder2"),
    ("megadolphin", "Cognitive Computations", "US", "US", "Llama"),
    ("samantha-mistral", "Cognitive Computations", "US", "FR", "Mistral"),
    ("mistral-openorca", "Open-Orca", "US", "FR", "Mistral"),
    ("mistrallite", "Amazon", "US", "FR", "Mistral"),
    ("yarn-mistral", "Nous Research", "US", "FR", "Mistral"),
    ("zephyr", "Hugging Face", "US", "FR", "Mistral"),
    ("stablelm-zephyr", "Stability AI", "GB", None, None),
    ("notus", "Argilla", "US", "FR", "Zephyr (Mistral)"),
    ("notux", "Argilla", "US", "FR", "Mixtral"),
    ("neural-chat", "Intel", "US", "FR", "Mistral"),
    ("starling-lm", "Berkeley NEST", "US", "FR", "OpenChat (Mistral)"),
    ("wizardlm2", "Microsoft WizardLM", "US", "FR", "Mistral and Mixtral"),
    ("meditron", "EPFL", "CH", "US", "Llama 2"),
    ("xwinlm", "Xwin-LM", "CN", "US", "Llama 2"),
    ("sailor", "Sea AI Lab", "SG", "CN", "Qwen"),
    # China
    ("qwen", "Alibaba", "CN", None, None), ("codeqwen", "Alibaba", "CN", None, None),
    ("qwq", "Alibaba", "CN", None, None), ("marco-o1", "Alibaba", "CN", None, None),
    ("deepseek", "DeepSeek", "CN", None, None), ("glm", "Zhipu AI", "CN", None, None),
    ("codegeex", "Zhipu AI", "CN", None, None), ("kimi", "Moonshot AI", "CN", None, None),
    ("minimax", "MiniMax", "CN", None, None), ("yi", "01.AI", "CN", None, None),
    ("internlm", "Shanghai AI Lab", "CN", None, None), ("minicpm", "OpenBMB", "CN", None, None),
    ("opencoder", "INF", "CN", None, None), ("smallthinker", "PowerInfer", "CN", None, None),
    ("mimo", "Xiaomi", "CN", None, None), ("hy4", "Tencent", "CN", None, None),
    ("bge", "BAAI", "CN", None, None), ("openchat", "OpenChat (Tsinghua)", "CN", None, None),
    # France
    ("mistral", "Mistral AI", "FR", None, None), ("mixtral", "Mistral AI", "FR", None, None),
    ("codestral", "Mistral AI", "FR", None, None), ("devstral", "Mistral AI", "FR", None, None),
    ("magistral", "Mistral AI", "FR", None, None), ("ministral", "Mistral AI", "FR", None, None),
    ("mathstral", "Mistral AI", "FR", None, None), ("nuextract", "NuMind", "FR", None, None),
    # Elsewhere
    ("falcon", "Technology Innovation Institute", "AE", None, None),
    ("command-r", "Cohere", "CA", None, None), ("command-a", "Cohere", "CA", None, None),
    ("aya", "Cohere", "CA", None, None),
    ("exaone", "LG AI Research", "KR", None, None), ("solar", "Upstage", "KR", None, None),
    ("tinyllama", "SUTD", "SG", "US", "Llama 2 architecture"),
    ("mxbai", "Mixedbread", "DE", None, None),
    ("paraphrase-multilingual", "UKP Lab (SBERT)", "DE", None, None),
    ("stablelm", "Stability AI", "GB", None, None), ("stable-code", "Stability AI", "GB", None, None),
    ("stable-beluga", "Stability AI", "GB", "US", "Llama 2"),
    # United States
    ("llama", "Meta", "US", None, None), ("codellama", "Meta", "US", None, None),
    ("phind-codellama", "Phind", "US", "US", "Code Llama"),
    ("llava", "LLaVA team (UW–Madison, Microsoft)", "US", "US", "Llama or Vicuna"),
    ("bakllava", "SkunkworksAI", "US", "FR", "Mistral"),
    ("gemma", "Google", "US", None, None), ("codegemma", "Google", "US", None, None),
    ("shieldgemma", "Google", "US", None, None), ("medgemma", "Google", "US", None, None),
    ("embeddinggemma", "Google", "US", None, None), ("translategemma", "Google", "US", None, None),
    ("functiongemma", "Google", "US", None, None),
    ("gpt-oss", "OpenAI", "US", None, None),
    ("phi", "Microsoft", "US", None, None), ("orca2", "Microsoft", "US", "US", "Llama 2"),
    ("wizardlm", "Microsoft WizardLM", "US", "US", "Llama"),
    ("wizardcoder", "Microsoft WizardLM", "US", "US", "Code Llama"),
    ("wizard-math", "Microsoft WizardLM", "US", "US", "Llama 2"),
    ("all-minilm", "Microsoft", "US", None, None),
    ("granite", "IBM", "US", None, None),
    ("nemotron", "NVIDIA", "US", None, None), ("llama3-chatqa", "NVIDIA", "US", "US", "Llama 3"),
    ("olmo", "Allen Institute for AI", "US", None, None), ("molmo", "Allen Institute for AI", "US", None, None),
    ("tulu", "Allen Institute for AI", "US", "US", "Llama"),
    ("nomic-embed", "Nomic AI", "US", None, None),
    ("snowflake-arctic", "Snowflake", "US", None, None),
    ("dbrx", "Databricks", "US", None, None),
    ("lfm", "Liquid AI", "US", None, None),
    ("moondream", "Moondream", "US", None, None),
    ("smollm", "Hugging Face", "US", None, None),
    ("starcoder", "BigCode (Hugging Face, ServiceNow)", "US", None, None),
    ("granite-code", "IBM", "US", None, None),
    ("vicuna", "LMSYS", "US", "US", "Llama"),
    ("orca-mini", "Pankaj Mathur", "US", "US", "Llama"),
    ("nexusraven", "Nexusflow", "US", "US", "Code Llama"),
    ("firefunction", "Fireworks AI", "US", "US", "Llama 3"),
    ("sqlcoder", "Defog", "US", "US", "StarCoder or Llama"),
    ("duckdb-nsql", "MotherDuck", "US", "US", "Llama 2"),
    ("reflection", "HyperWrite", "US", "US", "Llama 3.1"),
    ("bespoke-minicheck", "Bespoke Labs", "US", None, None),
    ("magicoder", "UIUC", "US", "US", "Code Llama"),
    ("pplx", "Perplexity", "US", None, None),
    ("llama3-gradient", "Gradient AI", "US", "US", "Llama 3"),
    ("llama3-groq-tool-use", "Groq", "US", "US", "Llama 3"),
]


def origin(name):
    """{"maker", "country", "code", "flag", "base", "base_country", "us"} for a
    model name such as "llama3.1:8b" or "hf.co/user/model"; "us" is True only
    when both the maker and any base model are from the United States."""
    base = name.split(":")[0].split("/")[-1].lower()
    for prefix, maker, code, base_code, base_model in _TABLE:
        if base.startswith(prefix):
            country, flag = COUNTRIES[code]
            out = {"maker": maker, "code": code, "country": country, "flag": flag,
                   "base": base_model, "base_country": COUNTRIES[base_code][0] if base_code else None,
                   "us": code == "US" and base_code in (None, "US")}
            if base_code and base_code != code:   # show the base model's flag too
                out["flag"] = flag + COUNTRIES[base_code][1]
            return out
    return {"maker": None, "code": None, "country": "unknown", "flag": UNKNOWN_FLAG, "base": None,
            "base_country": None, "us": False}


def describe(o):
    """"Meta, United States" or "Perplexity, United States; based on DeepSeek-R1 (China)"."""
    if not o["maker"]:
        return "Origin unknown"
    text = f"{o['maker']}, {o['country']}"
    if o["base"] and o["base_country"] != o["country"]:
        text += f"; based on {o['base']}" + (f" ({o['base_country']})" if o["base_country"] else "")
    return text


if __name__ == "__main__":
    import catalog
    for m in catalog.library():
        o = origin(m["name"])
        print(f"{o['flag']:4} {'US ' if o['us'] else '   '} {m['name']:28} {describe(o)}")
