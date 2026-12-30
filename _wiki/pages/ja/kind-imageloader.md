title: LoaderPlugin
lead: ファイルを画像として読み込むプラグインです。
alias: ローダー イメージローダー ImageLoader 画像 読み込み サムネイル プラグイン

## 役割 {#role data-alias="役割 グループ どのプログラムでも 画像 読み込み"}

LoaderPlugin は、「どのプログラムでも使われるもの」のグループに入る種類で、サムネイルや大きく表示する画像のために、ファイルを画像として読み込みます。インストールすると、画像として読み込めるファイルが増えます。

※ ほかの種類とグループについて、くわしくは「[種類の一覧](kinds.md)」をご覧ください。

## 使われる場所 {#where data-alias="GridViewer サムネイル FileViewer WebUI Indexer Batch Renamer"}

[Viewer](structure.md#viewer) では、[GridViewer Panel](panel-grid.md) のサムネイル（1）と、[FileViewer Panel](panel-content-viewer.md) に表示する画像（2）の読み込みに使われます。[Batch Renamer Panel](panel-batch-renamer.md) などのサムネイルにも使われます。

ほかのプログラムでは、次のことに使われます。

- [WebUI](structure.md#webui)：サムネイルの読み込みと、ZIP ファイルの中のファイルの取り出し
- [Indexer](structure.md#indexer)：[color](extension-color.md)・[wd14](extension-wd14.md)・[florence](extension-florence.md) が、色・タグ・説明文を記録するための画像の読み込み

![Viewer の画面。1 は GridViewer Panel のサムネイル、2 は FileViewer Panel の画像](kind_imageloader)

※ 動画やアニメーション画像の再生は、GridViewer Panel に並んだサムネイルの場所では [GridPlugin](kind-grid.md)、FileViewer Panel では [ViewerPlugin](kind-viewer.md) が受け持ちます。

## プラグインの使われ方 {#use data-alias="優先 順番 順序 読み込めない Windows サムネイル"}

ファイルの拡張子に対応した LoaderPlugin が、決まった順に 1 つずつ読み込みを試します。最初に読み込めたプラグインの画像が使われます。どれも読み込めないファイルは、最後に、Wafer に最初から入っている system_thumbnail Plugin が Windows のサムネイルを読み込みます。

ZIP ファイルの中のファイルは、zip Plugin が取り出してから、残りのプラグインが同じ順に読み込みを試します。

※ 拡張機能の LoaderPlugin のオンとオフは、[Plugin Manager Panel](panel-plugin-manager.md) で切り替えられます。くわしくは「[プラグインを有効にする](extensions.md#manager)」をご覧ください。

## この種類のプラグイン {#plugins data-alias="zip image system_thumbnail 組み込み"}

上にあるプラグインから順に、読み込みを試します。

| 名前 | 拡張機能 | 初期設定 | 概要 |
|---|---|---|---|
| [zip](extension-zip.md#loader-zip) | [zip](extension-zip.md) | オン | ZIP ファイルの中のファイルを取り出し、ほかのプラグインで読み込めるようにする |
| [image](extension-image.md#loader-image) | [image](extension-image.md) | オン | JPEG・PNG・BMP・GIF・WebP の読み込み |
| system_thumbnail | 組み込み | いつもオン | Windows のサムネイルの読み込み。すべてのファイルに対応 |
