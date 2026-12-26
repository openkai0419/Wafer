title: GridPlugin
lead: GridViewer Panel で、ファイルを開かなくても、中身を表示・再生できるようにするプラグインです。
alias: グリッド セル サムネイル 再生 プレビュー プラグイン

## 役割 {#role data-alias="役割 グループ Viewer 表示できる形式 セル"}

GridPlugin は、「Viewer で表示できる形式を増やすもの」のグループに入る種類で、[GridViewer Panel](panel-grid.md) のセル（ファイル 1 つ分の枠）の中身を受け持ちます。インストールすると、セルの中で表示・再生できるファイルの種類が増えます。

※ ほかの種類とグループについて、くわしくは「[種類の一覧](kinds.md)」をご覧ください。

## 使われる場所 {#where data-alias="GridViewer 動画 アニメーション画像 再生"}

GridViewer Panel に並んだファイルのうち、対応する GridPlugin があるファイルのセルで使われます。アニメーション画像は表示されると動き、動画はカーソルを合わせるか選択すると再生が始まります。それまでは、[LoaderPlugin](kind-imageloader.md) が読み込んだサムネイルが表示されます。

[FileViewer Panel](panel-content-viewer.md) での表示・再生は、[ViewerPlugin](kind-viewer.md) が受け持ちます。

![GridViewer Panel で、アニメーション画像が動いている間に、カーソルを合わせた動画の再生が始まるところ。写真は動かない](kind_grid)

※ 動画の再生が始まる条件は変更できます。くわしくは「[video](extension-video.md#grid-video)」をご覧ください。

## プラグインの使われ方 {#use data-alias="Grid Priority 優先 順番 Order 引き受ける"}

同じファイルを表示できる GridPlugin が複数あるときは、[Plugin Manager Panel](panel-plugin-manager.md) の **Order** Tab の **Grid Priority** で上にあるものが表示を受け持ちます。対応する GridPlugin がないファイルのセルには、LoaderPlugin が読み込んだサムネイルが表示されます。

![Plugin Manager Panel の Order Tab の Grid Priority](kind_grid_priority)

※ **Order** Tab の使い方について、くわしくは「[Plugin Manager Panel](panel-plugin-manager.md)」をご覧ください。

## この種類のプラグイン {#plugins data-alias="zip animated video"}

**Grid Priority** の初期設定の順です。上にあるものほど優先されます。

| 名前 | 拡張機能 | 初期設定 | 概要 |
|---|---|---|---|
| [zip](extension-zip.md#grid-zip) | [zip](extension-zip.md) | オン | ZIP ファイルの中のファイルの表示 |
| [animated](extension-animated.md#grid-animated) | [animated](extension-animated.md) | オン | アニメーション画像の繰り返し再生 |
| [video](extension-video.md#grid-video) | [video](extension-video.md) | オン | 動画の再生 |
