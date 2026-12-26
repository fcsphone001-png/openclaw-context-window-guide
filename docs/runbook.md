# 操作手冊｜在另一台 OpenClaw 調整 Context

[首頁](../README.md) · [不用下指令的交辦方式](../PROMPT.md) · [案例與實測](case-study.md)

以下以 macOS / Linux、Bash 或 Zsh、Python 3.9+、OpenClaw 2026.12.15 示範。預設只處理**目前帳號可用的 OpenAI GPT 對話模型**。其他供應商、第三方代理、直接 API、受管原生執行緒與舊版本可能有不同規則。

> **先確認授權範圍。** 以下是管理者在目標主機的做法，不是叫聊天助理繞過平台權限執行。若平常由受管設定工具、組態管理或管理員部署，請把差異交給原本的管道，不直接改受管檔案。任何一步報錯，停在那一步；不要整頁一次貼進終端機。

## 0. 分辨要改哪個欄位

| 位置 | 意義 | 本流程 |
| --- | --- | --- |
| `models.providers.openai.models[].id` | 供應商內部的模型 ID | 例如 `gpt-6.3-astra`，這裡不加 `openai/` |
| `name` | 顯示名稱 | 新列帶上；合併既有列不改名稱 |
| `contextWindow` | 目錄或設定宣告的模型視窗 | 查證，不憑空放大 |
| `contextTokens` | 這個模型的使用預算 | **本次唯一要調整的容量欄位** |
| `maxTokens` | 輸出上限 | 不動 |
| `agents.defaults.model` | 預設與備援選擇 | 不動 |
| `agents.defaults.models` | 模型層的其他設定，例如別名、參數 | 不動 |

若 App 已對這個模型提供可用的單一對話選項，而且你只想改一串，就用該選項，不要執行下方共用設定。單串的 `contextWindow` 是模型列出的選項 ID，與上表模型物件中的數字不是同一回事。沒有選項時，`/context` 不是設定容量的指令。

## 1. 盤點並保留原始設定

先確認登入身分、profile、Gateway、模型路由和要影響的使用者。以下命令假設 CLI 預設就指向正確實例；如果你使用其他 profile，**所有**指令都要選同一個。若 CLI 實際指向遠端 Gateway，本機設定檔不一定是遠端的來源，先確認再做。

```sh
openclaw --version
openclaw config file --json
openclaw config set --help
openclaw config validate --json
openclaw models list --all --provider openai --json
openclaw config get agents.defaults.model --json
```

確認 `config set` 支援 `--merge`、`--strict-json`、`--dry-run`，且此版本對供應商的 `models` 陣列**按 ID 合併**。若不確定，先在隔離環境測試；不要改以 `--replace` 強行覆寫。檢查目錄的 `available`、`contextTokens`、`contextWindow`，並和使用中對話的帳號選單比對。`--all` 會看到目錄項目，不等於全部可用。

### 僅限本機、單一來源的設定檔

以下建立只有自己可讀的工作目錄。備份可能包含密鑰，**不要上傳、貼到聊天或放入 Git**。如有 `$include`、符號連結、環境替換、遠端或多檔管理，請由原部署流程備份真正的來源與相依檔，不要把下面的單檔備份當作完整回復點。

```sh
umask 077
work=$(mktemp -d "$HOME/.oc-context.XXXXXXXX")
cfg=$(openclaw config file --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["path"])')
printf 'Private work dir: %s\n' "$work"
test -d "$work" && test -f "$cfg" && test ! -L "$cfg" &&
  cp -p "$cfg" "$work/original.json5" &&
  chmod 600 "$work/original.json5" &&
  cmp -s "$cfg" "$work/original.json5" && echo 'Backup OK'
```

**未看見 `Backup OK` 就停。** 同一個終端機內繼續。若初始設定檔不存在，先確認是全新安裝，透過原管理流程建立回復點，不要自行猜檔案位置。

```sh
field=models.providers.openai.models
openclaw models list --all --provider openai --json > "$work/catalog.json"
openclaw config get "$field" --json > "$work/current.json"
```

- 讀取成功：在本機確認 `current.json` 是陣列，記錄變更前的原始欄位、預設與備援。`config get` 可能有遮蔽值或自動補齊的欄位，**絕不能拿它當成可回寫的完整備份**。
- 明確顯示路徑沒有設定：交叉核對原始來源的確沒有自訂列，才使用下方的 `--no-entries`。指令失敗也會留下空檔，不能靠空檔判定。
- 權限拒絕、找不到執行檔、連線失敗、輸出不完整或其他錯誤：先解決問題，不要當作空陣列。

## 2. 先試一個模型：產生最小差異

先下載這個 repo，進入專案根目錄。以 `gpt-6.3-astra` 示範；若目標機沒有這個模型，換成該機目錄中的 ID。以下 **A、B 擇一**，不會寫入 OpenClaw。

**A．已有模型陣列，或陣列為 `[]`：**

```sh
python3 tools/context_plan.py plan --catalog "$work/catalog.json" \
  --current "$work/current.json" --model gpt-6.3-astra > "$work/plan.json"
```

**B．已確認根本沒有自訂模型列：**

```sh
python3 tools/context_plan.py plan --catalog "$work/catalog.json" \
  --no-entries --model gpt-6.3-astra > "$work/plan.json"
```

在本機檢視 `plan.json`。工具只接受 `openai/gpt-*`、明確 `available: true`、正整數的預算與上限。已滿、資料不明、原值衝突會略過；重複 ID、格式錯誤會停止。若目錄上限是自訂值，需另外與官方模型規格及帳號政策交叉核對。**工具無法判斷管理員是否刻意設了較低上限。**

新列與舊列應分別類似以下形式。兩個例子是**二選一**，不可同時加入同 ID：

```json
[{"id":"gpt-6.3-astra","name":"GPT-6.3 Astra","contextTokens":1050000}]
```

```json
[{"id":"gpt-6.3-astra","contextTokens":1050000}]
```

不用 Python 工具時，也可根據目標機資料手工建立上述最小差異檔。新列用查得的名稱；舊列不帶名稱，避免改掉自訂名稱。不得含 API Key、金鑰參照、請求標頭或其他不相關內容。

## 3. 先預演，取得同意才寫入

**只做預演**，下列命令不修改設定。確認輸出只包含要求的模型、數字與必要的新列名稱。

```sh
cat "$work/plan.json"
test -s "$work/plan.json" &&
  openclaw config set "$field" "$(cat "$work/plan.json")" --strict-json --merge --dry-run
```

確認計畫不是空陣列、預演成功、影響範圍得到同意，並確保沒有其他人同時改設定。預演只檢查變更，不能證明帳號真的能用這個容量。

**以下才會寫入共用設定。** 若 `cmp` 發現來源已變，這個區塊不會提交；請重新盤點，不要刪除檢查。這是額外的本機檢查，不是跨機器鎖。受管平台要求核准時，以原核准流程為準。

```sh
if test -s "$work/plan.json" && cmp -s "$cfg" "$work/original.json5"; then
  openclaw config set "$field" "$(cat "$work/plan.json")" --strict-json --merge
else
  echo '停止：差異檔缺失，或原設定已改變。'
fi
```

若 CLI 明確表示等待核准、需要重啟或狀態不明，先確認進度與實際讀回值。不盲目重送、不強制重啟。此案例支援熱套用，不表示其他版本也一樣。`config patch` 的陣列語義可能是整體替換，不是此處的 `config set --merge`。

## 4. 驗收必須分三層

**第一層：設定有效且已儲存。** 回讀目標模型，確認同一筆的其他欄位、其他模型、預設與備援未被改動。完整輸出留在本機。注意 `--json` 型態的 `config get` 讀值可能包含補齊值；需要精確核對「是否有手動設定」時，以受管工具或原始設定的實際差異為準。

```sh
openclaw config validate --json
openclaw config get "$field" --json > "$work/saved.json"
openclaw config get agents.defaults.model --json
```

**第二層：執行中目錄已更新。** 先讀 CLI，再確認同帳號的 App 選單。若能使用該 Gateway 的唯讀 RPC，也可以用 `models.list` 交叉核對；不要貼出包含帳號資料的完整回應。此工具只核對計畫中列出的目錄值和可用性。

```sh
openclaw models list --all --provider openai --json > "$work/after.json" &&
  python3 tools/context_plan.py verify --catalog "$work/after.json" --plan "$work/plan.json"
```

**第三層：新一輪的實際視窗。** 同一模型、同一帳號、同一執行模式，送出一則簡短的新訊息，使用 [驗收提示詞](../PROMPT.md)。查看 `/status`、`/context`，能取得同回合且已驗證的 Codex `model_context_window` 時另記該值。只需要計量資料，不要上傳原始事件、截取聊天內容或查其他人的對話。看不到精確值就標「未驗證」。

記錄範例：

```text
模型：GPT-6.3 Astra / OpenAI Codex
設定：272,000 → 1,050,000；目錄：1,050,000
當輪視窗：258,400 → 828,400（本例，不是其他主機的保證）
預設與備援：維持；其他模型：尚未試跑
```

## 5. 再批次調整其他模型

只在試跑符合需求、批次共用範圍獲得授權後繼續。**重新做第 1 步，建立新的 `work` 與新備份**，保留第一階段的原始回復點。已經有試跑列，此時不要再用 `--no-entries`。

```sh
python3 tools/context_plan.py plan --catalog "$work/catalog.json" \
  --current "$work/current.json" --all-available > "$work/plan.json"
```

逐筆檢查，省略未獲同意的模型，再重做第 3、4 步。每筆取自己的上限，已達上限的試跑模型不會重寫。本案例為 1 筆試跑 + 8 筆批次；其他機器的數量與上限可能不同。若只授權幾個模型，逐一用 `--model` 規劃，不要直接套全部。

## 6. 還原與故障排除

還原前，先將變更前、變更後和現在三者比對。只有明確屬於這次變更的差異才可以還原。若其他人後來更動過同一筆，先停下來協調。不要直接用舊備份覆蓋目前整個設定檔。

- **原本已有明確的 `contextTokens`：** 以 `id` 與原始數字產生反向差異，仍使用 `--strict-json --merge --dry-run` 預演，核准後再合併。不要猜原值一定是 272000。
- **原本有這個模型，但沒有 `contextTokens` 欄位：** 用原管理介面只移除該欄位，讓模型恢復使用原來的預設。若以 CLI 處理，先核對原始陣列索引和 ID，再執行下方的預演。`[0]` 只是範例。
- **原本沒有該模型列：** 只移除這次新增、沒有後續變動的那一列。刪除多列時每次重新核對 ID 和索引。不要刪除既有的供應商、其他模型或整個 `models` 設定。
- **原本完全沒設定模型陣列：** 只有能證明目前所有列均為本次建立、且沒有其他變動時，才考慮移除該陣列覆寫。空陣列和原本未設定不一定等價。

```sh
# 範例僅做預演：確認這是原本存在、只需移除覆寫的正確模型索引。
openclaw config unset 'models.providers.openai.models[0].contextTokens' --dry-run
```

確認預演結果與核准範圍一致後，才可用同一路徑移除 `--dry-run` 執行。回復後再跑第 4 步，用回復目標值比對；不要把原本的「升高上限」計畫拿來當回復的預期值。

| 現象 | 怎麼判讀 |
| --- | --- |
| `name` 必填 | 確認這是新增列，再補上目錄中的正式名稱；先確認未寫入。 |
| 路徑不存在 | 先核對 profile、版本和 ID。新機可能只使用內建模型，不能把拒絕或讀取失敗視為空設定。 |
| `--merge` 不支援、預演失敗 | 停止；使用此版本支援的受管設定方式，不改用整體替換。 |
| 目錄已更新，當輪仍顯示舊值 | 先送下一輪；已綁定的原生執行緒可能保留原值。需要新對話時先徵得同意，不刪舊對話。 |
| 顯示 1.1M，實際不到 1M | 簡寫、快照、帳號上限與原生保留可能不同。分開記錄，不用顯示值反推容量。 |
| 變慢、用量或費用增加 | 改回原覆寫或較合適的預算，確認來源與用量；不要自行換成付費 API。 |

### 離線工具的退出碼

`0`：有計畫或驗證成功。`1`：目錄回讀有差異。`2`：格式、輸入或參數錯誤。`3`：沒有可調整的項目，不執行寫入。工具不存取帳號、Gateway、網路或憑證；也不會自行備份或復原。

參考：[CLI 設定語義](https://docs.openclaw.ai/cli/config) · [模型與供應商](https://docs.openclaw.ai/gateway/config-tools/custom-providers) · [Codex 設定](https://docs.openclaw.ai/plugins/codex-harness/configuration)
