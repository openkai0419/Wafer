title: ViewerPlugin
lead: FileViewer Panel でファイルを表示するプラグインです。
alias: ビューア 表示 プラグイン

## 役割 {#role data-alias="役割 グループ Viewer 表示できる形式"}

ViewerPlugin は、「Viewer で表示できる形式を増やすもの」のグループに入る種類で、[FileViewer Panel](panel-content-viewer.md) の中身を受け持ちます。インストールすると、FileViewer Panel で表示できるファイルの種類と、表示中にできる操作が増えます。

※ ほかの種類とグループについて、くわしくは「[種類の一覧](kinds.md)」をご覧ください。

## 使われる場所 {#where data-alias="FileViewer ダブルクリック 表示"}

[GridViewer Panel](panel-grid.md) でファイルをダブルクリックすると、FileViewer Panel に表示されます。表示するのは、そのファイルの拡張子に対応した ViewerPlugin です。GridViewer Panel のセルの中身は [GridPlugin](kind-grid.md)、画像の読み込みは [LoaderPlugin](kind-imageloader.md) が受け持ちます。

![FileViewer Panel（右の ］ の範囲）にファイルを表示したところ](kind_viewer)

## プラグインの使われ方 {#use data-alias="Viewer Priority 優先 順番 Order 引き受ける"}

1 つのファイルを表示できる ViewerPlugin が複数あるときは、Plugin Manager Panel の **Order** Tab の **Viewer Priority** で上にあるものが表示を受け持ちます。どれも表示できないファイルは、組み込みの image Plugin が表示します。

![Plugin Manager Panel の Order Tab の Viewer Priority](kind_viewer_priority)

※ **Order** Tab の使い方について、くわしくは「[Plugin Manager Panel](panel-plugin-manager.md#order)」をご覧ください。

※ 組み込みの image Plugin が画像を元の大きさで表示するには、拡張機能 [image](extension-image.md) のインストールが必要です。

## この種類のプラグイン {#plugins data-alias="zip animated video image 組み込み"}

zip Plugin・animated Plugin・video Plugin は **Viewer Priority** の初期設定の順です。上にあるものほど優先されます。image Plugin はいつも最後です。

| 名前 | 拡張機能 | 初期設定 | 概要 |
|---|---|---|---|
| [zip](extension-zip.md#viewer-zip) | [zip](extension-zip.md) | オン | ZIP ファイルの中のファイルの表示 |
| [animated](extension-animated.md#viewer-animated) | [animated](extension-animated.md) | オン | アニメーション画像の繰り返し再生 |
| [video](extension-video.md#viewer-video) | [video](extension-video.md) | オン | 動画の再生 |
| image | 組み込み | いつもオン | ほかのプラグインが引き受けないファイルの表示 |
