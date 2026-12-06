## 日本語

別のコマで大きな吹き出しの［重なる吹き出しを結合］をオンにすると、元のコマのわずかな重なりが外れる問題を修正しました。結合判定の解像度をコマごとに分けています。Forge Neoで1 pxの重なりを使い、画面とPNG書き出しで結合が維持されることを確認しました。

ZIPで更新する場合は、解凍した拡張のファイルを既存の拡張フォルダーに上書きし、Forge Neoを再起動してください。既存の設定とプロジェクトは引き続き使えます。

## English

Enabling merge for a large bubble in another panel no longer breaks existing merges with narrow overlaps. The editor and Pillow export use a separate sampling grid for each merge scope. We confirmed the fix in Forge Neo with a one-pixel overlap in the editor and the exported PNG.

For ZIP installations, update the files in the existing extension folder, then restart Forge Neo. Existing settings and projects remain compatible.
