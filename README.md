# OpenClaw 的 Context 要怎麼從 272K 開到 1M？

**先看帳號列出的上限，試一個模型，再決定要不要套用到其他模型。** 這份繁中操作指南以 OpenClaw 2026.12.15、OpenAI Codex 與 ChatGPT OAuth 登入為例。這是設定調整，不是升級 OpenClaw，也不需要為此改用 API Key。

> 想交給另一台 OpenClaw 做？開啟 **[可直接複製的交辦文字](PROMPT.md)**，先貼第一段。收回盤點結果再授權試跑，別直接貼整份模型陣列。

## 先看結果

同一個 GPT-6.3 Astra 對話，有三個容易混淆的數字：

| 看的是什麼 | 調整前 | 調整後 |
| --- | ---: | ---: |
| 模型目錄的標稱上限 `contextWindow` | 1,050,000 | 1,050,000 |
| OpenClaw 模型預算 `contextTokens` | 272,000 | 1,050,000 |
| Codex 當輪回報的有效視窗 `model_context_window` | 258,400 | **828,400** |

**這一次，實際視窗約為原本的 3.21 倍。** 改動的是第二列，驗收看第三列。不是每個帳號都能拿到相同數字，也沒有用百萬 tokens 的長文做壓力測試。後續 9 個模型全部通過設定及清單回讀；只有 GPT-6.3 Astra 做了當輪有效視窗比對。

## 選一條路開始

1. **交給 OpenClaw 操作** → [分階段提示詞](PROMPT.md)：盤點、試一個、下一輪驗收、再批次套用。
2. **自己用終端機操作** → [逐步操作與還原](docs/runbook.md)：含備份、單一模型、批次預演、核對與故障排除。
3. **想知道怎麼查出來的** → [完整案例](docs/case-study.md)：從 272K / 1M 的疑問、第一次驗證失敗，到 9 個模型的最後結果。
4. **想先在本機練習** → 使用下方離線範例。只需要 Python 3.9+ 標準函式庫，不需要 GitHub Token、OpenClaw 或登入資訊。

## 先做唯讀盤點

在目標主機、正確的使用者與 profile 下執行：

```sh
openclaw --version
openclaw models list --all --provider openai --json
openclaw config get models.providers.openai.models --json
```

最後一條若回報該路徑未設定，可能只是沿用內建目錄。**沒設定、權限不足、讀取失敗是三種不同情況。** 不要把整份設定或終端機輸出貼到公開場合。

實際要調整的是 `models.providers.openai.models[]` 中對應 `id` 的 **`contextTokens`**。不要假造模型的 `contextWindow`，也不要把 `maxTokens` 或 `/think max` 當成視窗開關。這是同一個 Gateway 上該模型的設定，不限於你正在看的聊天室。

## 不碰正式設定，先跑範例

在本專案根目錄執行：

```sh
python3 tools/context_plan.py plan --catalog examples/catalog-before.json \
  --no-entries --model gpt-6.3-astra
python3 -m unittest discover -s tests -v
```

第一行只會輸出一筆待合併的 JSON，**不呼叫 OpenClaw、不連網、不改檔**。在真實主機，只有確認原本沒有自訂模型陣列時才能用 `--no-entries`；其他情況請用 `--current`。完整用法見 [操作手冊](docs/runbook.md)。

- [九個模型的示範目錄](examples/catalog-before.json)：只重建必要欄位，非帳號匯出檔。
- [案例最後的九筆設定](examples/observed-after.json)：供比對，不是通用安裝檔。
- [離線規劃與驗證工具](tools/context_plan.py) · [測試](tests/test_context_plan.py)

## 適用界線

- 不保證更大的視窗等於更好的記憶、完全不壓縮、較多訂閱額度或不限長度的輸出。既有摘要不會自動還原。
- 長對話可能增加延遲和用量；若走直接 API，還要確認當前模型的長上下文計費。這份操作不代替帳號授權，也不變更計費路由。
- 不改其他供應商、預設模型、備援順序、登入方式、推理等級或權限。若管理介面要求核准或重啟，依目標主機規則處理。
- 這是實測紀錄，不是 OpenClaw 或 OpenAI 官方文件。其他版本以目標機 `--help`、模型清單與實際回報為準。

## 官方參考

[模型清單](https://docs.openclaw.ai/cli/models) · [設定指令](https://docs.openclaw.ai/cli/config) · [Codex 模型探索](https://docs.openclaw.ai/plugins/codex-harness/model-discovery) · [Codex 設定與限制](https://docs.openclaw.ai/plugins/codex-harness/configuration) · [OpenAI 設定](https://docs.openclaw.ai/providers/openai/setup) · [2026.12.10 版本說明](https://docs.openclaw.ai/releases/2026.12.10)
