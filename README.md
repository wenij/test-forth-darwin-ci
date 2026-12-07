# iForth Darwin CI

在 `macos-26` arm64 runner 上，以一般 Forth INCLUDE 編譯同一份測試。工作流程先確認
原生 arm64 和 Rosetta 已可執行，然後交錯量測現行 A64、候選 safe A64、候選選用
數值模式和 Rosetta x64。每項先暖身一次，正式量七輪，並檢查數值、排序結果、
陣列與堆疊深度。Job summary 有中位數、MAD 與配對勝數，完整樣本在 `darwin-comparison`。

fib、bubble、fannkuch-heap、sieve-heap 在 Rosetta 下單次不到一秒，共用 runner 的一次延遲就可能和整個
樣本一樣長。這四項每一輪依該輪的角色順序輪流跑三遍，每個角色取三次中最短的時間作為該輪樣本；
`samples[].runs` 保存三次的原始時間，`repeat` 記錄規則。其餘四項每輪只跑一次。2026-12-04 以前的
收據每輪都只量一次。

六項原始工作和兩項 heap 對照均有 Rosetta 配對。兩個原始 CREATE 案例只量測原生 A64。
它們在 Rosetta 會反覆寫入與機器碼共頁的資料。Runner 時間屬於該 VM，M4
效能驗收需在 M4 上另跑。

## 執行

在 Actions 開啟 **Darwin arm64 and Rosetta**，選擇包含 `darwin-runtime.tar.gz`
的 Release tag，執行 **Run workflow**。同一個 job 完成全部配對。

Release 資產只有預建的 Darwin ARM64 和 x64 server、三個 image、啟動及數值
編譯所需的 Forth 檔、逐檔 SHA-256 清單。Git 提交保存測試工具與輸入。

`make-runtime.py` 從指定的 iForth Git 版本取出允許清單中的檔案，並加入已建置的候選
Darwin image。執行時提供 `--root`、`--stock`、`--candidate`、`--candidate-image`
與 `--out`。`--out` 使用全新路徑。

iForth copyright © Marcel Hendrix and contributors. 測試程式沿用 iForth 專案的
EXP-025 benchmark 與其數值參考。
