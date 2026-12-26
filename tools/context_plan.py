#!/usr/bin/env python3
"""Offline OpenClaw plan/verify helper. Only reads explicitly supplied JSON."""
import argparse
import json
import re
import sys
from pathlib import Path


ID = re.compile(r"gpt-[A-Za-z0-9][A-Za-z0-9._-]*")
PREFIX = "openai/"
# Keep token counts exactly representable by the JavaScript config reader.
MAX_SAFE_INTEGER = (1 << 53) - 1


class Invalid(ValueError):
    pass


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise Invalid("JSON 有重複欄位，請重新匯出。")
        result[key] = value
    return result


def read(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise Invalid("無法讀取完整 JSON。請檢查檔案、權限與匯出格式。") from None


def positive(n):
    return type(n) is int and 0 < n <= MAX_SAFE_INTEGER


def indexed(rows, *, catalog=False):
    if not isinstance(rows, list):
        raise Invalid("預期模型陣列。請確認資料來源，勿傳入完整設定檔。")
    result = {}
    for row in rows:
        if not isinstance(row, dict):
            raise Invalid("模型列格式不正確。")
        key = row.get("key" if catalog else "id")
        if not isinstance(key, str) or not key.strip() or key.strip() != key:
            raise Invalid("模型識別碼缺少或含多餘空白。")
        if catalog:
            if not key.startswith(PREFIX):
                continue
            key = key[len(PREFIX):]
        if key in result:
            raise Invalid("同一模型出現多次，請先確認來源與執行模式。")
        result[key] = row
    return result


def catalog_from(obj):
    if not isinstance(obj, dict) or not isinstance(obj.get("models"), list):
        raise Invalid("需要 openclaw models list --json 產生的物件。")
    rows = obj["models"]
    if "count" in obj and obj["count"] != len(rows):
        raise Invalid("模型清單筆數不符，請重新取得完整結果。")
    if obj.get("refreshFailed") or obj.get("pendingProviders"):
        raise Invalid("模型清單尚未更新完成。")
    return indexed(rows, catalog=True)


def candidate(key, row, old):
    if row.get("available") is not True:
        return None, "尚未確認可用"
    current, limit = row.get("contextTokens"), row.get("contextWindow")
    if not positive(current) or not positive(limit):
        return None, "缺少明確的整數預算或上限"
    if current >= limit:
        return None, "預算等於或大於目錄上限，不調低"
    patch = {"id": key}
    if old is not None:
        # config get can contain resolved and redacted fields. Never copy them.
        if "contextTokens" in old and old["contextTokens"] != current:
            return None, "原值與目錄不同，請人工核對"
        if "contextWindow" in old and old["contextWindow"] != limit:
            return None, "設定與目錄的上限不同，請人工核對"
    else:
        name = row.get("name")
        if (not isinstance(name, str) or not name.strip() or not name.isprintable()
                or len(name) > 160 or "$" in name):
            return None, "新列缺少可用的顯示名稱"
        patch["name"] = name.strip()
    patch["contextTokens"] = limit
    return patch, None


def plan(args, models):
    old = {} if args.no_entries else indexed(read(args.current))
    if args.model is not None:
        if not ID.fullmatch(args.model) or args.model not in models:
            raise Invalid("找不到指定的 openai/gpt-* 模型。--model 只填 gpt- 開頭的 ID。")
        targets = [args.model]
    else:
        targets = [key for key in models if ID.fullmatch(key)]
    result = []
    for key in targets:
        item, reason = candidate(key, models[key], old.get(key))
        if item is None:
            print(f"略過 {key}：{reason}", file=sys.stderr)
        else:
            result.append(item)
    if not result:
        print("無可套用差異；請勿執行 config set。", file=sys.stderr)
        return 3
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def verify(args, models):
    patches = indexed(read(args.plan))
    if not patches:
        raise Invalid("不能驗證空計畫。")
    failures = 0
    for key, patch in patches.items():
        expected = patch.get("contextTokens")
        if (not ID.fullmatch(key) or not positive(expected)
                or set(patch) - {"id", "name", "contextTokens"}):
            raise Invalid("計畫格式不符。")
        row = models.get(key, {})
        ok = (row.get("available") is True and row.get("contextTokens") == expected
              and row.get("contextWindow") == expected)
        if not ok:
            failures += 1
        print(f"{'OK' if ok else 'CHECK'} {key}  預期 {expected}")
    print(f"模型目錄：{len(patches) - failures}/{len(patches)} 符合；不代表當輪實測。")
    return int(bool(failures))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("plan", help="輸出最小 --merge 差異，不寫入設定")
    make.add_argument("--catalog", required=True)
    base = make.add_mutually_exclusive_group(required=True)
    base.add_argument("--current", help="models.providers.openai.models 的本機 JSON 陣列")
    base.add_argument("--no-entries", action="store_true", help="已親自確認沒有自訂模型列")
    scope = make.add_mutually_exclusive_group(required=True)
    scope.add_argument("--model", help="單一 gpt- 模型 ID，不含 openai/ 前綴")
    scope.add_argument("--all-available", action="store_true", help="列出所有符合條件的候選")
    check = commands.add_parser("verify", help="以新的模型目錄檢查指定差異")
    check.add_argument("--catalog", required=True)
    check.add_argument("--plan", required=True)
    args = parser.parse_args()
    try:
        models = catalog_from(read(args.catalog))
        return plan(args, models) if args.command == "plan" else verify(args, models)
    except Invalid as error:
        print(f"停止：{error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
