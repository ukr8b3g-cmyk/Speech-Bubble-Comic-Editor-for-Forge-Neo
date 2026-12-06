## 日本語

- ［重なる吹き出しを結合］を、重なっている吹き出しそれぞれでオンにすると、外周がひとつにつながります。同じコマ内、または同じページ上に配置した吹き出しが対象です。色・線・不透明度は一番下の吹き出しに揃います。
- 半透明の結合で重なり部分だけ濃くなる問題を修正しました。画面とPNG書き出しで、吹き出しの結合判定も揃えました。
- コミックのページ上に置いた要素をコマ枠より手前に描き、重なった位置では手前のレイヤーをクリックで選べます。
- 背景削除の実行に必要なONNX Runtimeが未導入の場合は、ローカルのForge画面から確認してセットアップできます。

既存の作品や設定を保持したまま更新できます。ZIPで更新する場合は、展開した拡張のファイルを既存の拡張フォルダーに上書きし、Forge Neoを再起動してください。

## English

- Enable **Merge with overlapping bubbles** on each bubble to give overlapping bubbles in the same panel or page a shared outer outline. The lowest bubble supplies the fill, outline and opacity.
- The merged bubble keeps even opacity across the overlap. The editor and PNG export use the same overlap rules.
- Page-level elements appear above panel borders in Comic Layout, and clicking an overlap selects the front layer.
- If ONNX Runtime is missing, the local Forge UI can set it up after confirmation for background removal.

Keep your existing project and settings files when updating. If you use the release ZIP, overlay the extension files in the existing extension folder, then restart Forge Neo.

Thanks to @Blezigen for the original contributions in [#3](https://github.com/ukr8b3g-cmyk/Speech-Bubble-Comic-Editor-for-Forge-Neo/pull/3) and [#4](https://github.com/ukr8b3g-cmyk/Speech-Bubble-Comic-Editor-for-Forge-Neo/pull/4).
