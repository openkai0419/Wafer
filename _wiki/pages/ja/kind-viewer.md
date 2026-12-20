title: ViewerPlugin
lead: FileViewerパネルでファイルを表示するプラグインです。
alias: ビューア 表示 プラグイン

## 役割 {#role data-alias="役割 グループ 標準パネル"}

ViewerPlugin は、標準パネル（[Panel メニュー](menu.md)の Core のラベルの下にあるパネル）に乗る画面の部品の 1 つで、FileViewerパネルの中身を受け持ちます。インストールすると、FileViewerパネルで表示できるファイルの種類と、表示中にできる操作が増えます。

※ ほかの種類とグループは「[種類の一覧](kinds.md)」をご覧ください。

## 使われる場所 {#where data-alias="FileViewer ダブルクリック 表示"}

GridViewerパネルでファイルをダブルクリックすると、FileViewerパネルに表示されます。表示するのは、そのファイルの拡張子に対応した ViewerPlugin です。GridViewerパネルのサムネイルは ViewerPlugin では変わらず、[GridPlugin](kind-grid.md) と [LoaderPlugin](kind-imageloader.md) が描きます。WebUI では使われません。

<!-- SHOT ![FileViewerパネルにファイルを表示したところ](kind_viewer) -->

## プラグインの使われ方 {#use data-alias="Viewer Priority 優先 順番 Order 引き受ける"}

1 つのファイルに対応する ViewerPlugin が複数あるときは、順に試し、最初に引き受けた ViewerPlugin だけが表示します。順は Plugin Managerパネルの **Order** タブの **Viewer Priority** で並べ替えられます。どれも引き受けないファイルは、組み込みの ViewerPlugin が表示します。

※ 組み込みの ViewerPlugin は Plugin Managerパネルに表示されず、オフにも並べ替えもできません。

※ **Order** タブの使い方は、「[Plugin Managerパネル](panel-plugin-manager.md)」をご覧ください。

## この種類のプラグイン {#plugins data-alias="zip animated video image 組み込み"}

表は、初期設定で試す順です。

| 名前 | 拡張機能 | 初期設定 | 概要 |
|---|---|---|---|
| zip | [zip](extension-zip.md) | オン | ZIP ファイルの中のファイルの表示 |
| animated | [animated](extension-animated.md) | オン | アニメーション画像の繰り返し再生 |
| [video](extension-video.md#viewer-video) | [video](extension-video.md) | オン | 動画の再生 |
| image | 組み込み | いつもオン | ほかの ViewerPlugin が引き受けないファイルの表示 |
