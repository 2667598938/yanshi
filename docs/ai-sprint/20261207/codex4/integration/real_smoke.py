"""真实供应商连通性冒烟测试：列出模型并发起一次最小对话。

密钥从仓库之外的私有文件读取（环境变量 YANSHI_SUPPLIERS_FILE 指定），
输出与结果文件中不包含任何密钥。每个供应商最多发起 3 次对话请求。
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = next(p for p in Path(__file__).resolve().parents if (p / "server" / "app" / "main.py").exists())
_FILE = os.environ.get("YANSHI_SUPPLIERS_FILE") or ""
if not Path(_FILE).is_file():
    sys.exit("请用环境变量 YANSHI_SUPPLIERS_FILE 指定仓库之外的供应商配置文件")
SUPPLIERS = json.loads(Path(_FILE).read_text(encoding="utf-8"))
OUT = Path(os.environ.get("YANSHI_INTEGRATION_OUT", REPO / "evidence"))
SKIP = re.compile(r"embed|rerank|whisper|tts|audio|image|dall|moderation|realtime|ocr|asr|speech|video|search|batch|finetune", re.I)
PREFER = re.compile(r"deepseek|qwen|hunyuan|glm|telechat|gpt-4o-mini|gpt-4\.1-mini|gpt-5-mini|lite|flash|turbo", re.I)


def call(url, key, payload=None, timeout=40):
    headers = {"Authorization": f"Bearer {key}", "Accept": "application/json"}
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode()
    started = time.time()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=timeout) as resp:
            return resp.status, json.loads(resp.read()), round((time.time() - started) * 1000)
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", "replace")
        try:
            body = json.loads(body)
        except json.JSONDecodeError:
            body = body[:200]
        return error.code, body, round((time.time() - started) * 1000)
    except Exception as error:  # 网络层错误
        return 0, f"{type(error).__name__}: {str(error)[:120]}", round((time.time() - started) * 1000)


def main():
    report = {}
    for name, cfg in SUPPLIERS.items():
        base, key = cfg["base_url"].rstrip("/"), cfg["api_key"]
        status, body, ms = call(f"{base}/models", key)
        entry = {"label": cfg["label"], "base_url": base, "models": {"status": status, "ms": ms}}
        ids = []
        if status == 200 and isinstance(body, dict) and isinstance(body.get("data"), list):
            ids = [item.get("id") for item in body["data"] if isinstance(item, dict) and item.get("id")]
            entry["models"].update(count=len(ids), sample=ids[:8])
        else:
            entry["models"]["error"] = str(body)[:200]
        chat_ids = [i for i in ids if not SKIP.search(i)]
        chat_ids.sort(key=lambda i: (0 if PREFER.search(i) else 1, len(i)))
        entry["chat"] = {"attempts": []}
        for model in chat_ids[:3]:
            status, body, ms = call(f"{base}/chat/completions", key, {
                "model": model, "max_tokens": 16,
                "messages": [{"role": "user", "content": "请只回复两个字：你好"}]})
            attempt = {"model": model, "status": status, "ms": ms}
            if status == 200 and isinstance(body, dict):
                try:
                    attempt["content"] = (body["choices"][0]["message"].get("content") or "")[:40]
                except (KeyError, IndexError, TypeError):
                    attempt["content"] = None
                attempt["usage"] = body.get("usage")
                attempt["reply_model"] = body.get("model")
            else:
                attempt["error"] = json.dumps(body, ensure_ascii=False)[:200] if not isinstance(body, str) else body
            entry["chat"]["attempts"].append(attempt)
            if status == 200 and attempt.get("content"):
                break
        ok = entry["chat"]["attempts"] and entry["chat"]["attempts"][-1].get("content")
        entry["ok"] = bool(status == 200 and ok) if entry["chat"]["attempts"] else False
        report[name] = entry
        m = entry["models"]
        print(f"[{'PASS' if entry['ok'] else 'FAIL'}] {cfg['label']} {base} :: 模型列表 HTTP {m['status']} {m['ms']}ms "
              f"数量={m.get('count', '-')}")
        for a in entry["chat"]["attempts"]:
            detail = a.get("content") or a.get("error") or ""
            print(f"       对话 {a['model']} HTTP {a['status']} {a['ms']}ms 用量={a.get('usage')} 回复={detail!r}")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "real-supplier-smoke.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    sys.exit(0 if all(v["ok"] for v in report.values()) else 1)


if __name__ == "__main__":
    main()
