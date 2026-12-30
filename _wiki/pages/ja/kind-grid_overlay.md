title: OverlayPlugin
lead: GridViewer Panel のセルに、バッジなどを重ねて表示するプラグインです。
alias: オーバーレイ 重ねる バッジ 印 しるし マーク サムネイル セル プラグイン

## 役割 {#role data-alias="役割 グループ サムネイルの表示を変えるもの"}

OverlayPlugin は、「Viewer のサムネイルの表示を変えるもの」のグループに入る種類です。[GridViewer Panel](panel-grid.md) のセルにバッジなどを重ねて、サムネイルを見ただけでファイルのことが分かるようにします。

Wafer には、ファイルに付けたマークをバッジで表示する mark_overlay Plugin が最初から入っています。

※ ほかの種類とグループについて、くわしくは「[種類の一覧](kinds.md)」をご覧ください。

## 使われる場所 {#where data-alias="GridViewer バッジ マーク 左上"}

GridViewer Panel のセルで使われます。mark_overlay Plugin のバッジは、マークを付けたファイルのセルの左上に表示されます。

※ マークは、メニューの [**Selection › Mark**](commands-selection.md#mark) で付けられます。

![GridViewer Panel。マークを付けたファイルのセルの左上に、バッジが表示されている](kind_overlay)

## プラグインの使われ方 {#use data-alias="重なる 並ぶ 切り替え Show overlay badges Overlay badge size"}

OverlayPlugin は、どれか 1 つではなく、すべて同時に使われます。表示のしかたは、セルの左上に並ぶバッジと、セル全体に描くものの 2 通りです。

複数のバッジがあるときは、セルの左上から右へ並び、入りきらないと次の行に続きます。並ぶのは 3 行までで、セルが小さいときはもっと少なくなります。収まらないときは、残りが 5 個なら「+5」のように表示されます。

- メニューの [**Widgets › GridViewer › Show overlay badges**](commands-widgets-gridviewer.md#grid.toggle_overlay) で、バッジを表示するかを切り替えられます。初期設定はオンです。
- メニューの [**Widgets › GridViewer › Overlay badge size**](commands-widgets-gridviewer.md#grid.set_overlay_size) で、バッジのサイズを変更できます。

※ バッジの表示について、くわしくは「[バッジの表示を変更する](panel-grid.md#badge)」をご覧ください。

## この種類のプラグイン {#plugins data-alias="mark_overlay 組み込み マーク 作る"}

| 名前 | 拡張機能 | 初期設定 | 概要 |
|---|---|---|---|
| mark_overlay | 組み込み | いつもオン | ファイルに付けたマークのバッジ |

自分で作った OverlayPlugin も使えます。くわしくは「[プラグインの作成](dev-plugin.md)」をご覧ください。

- セル全体に描く OverlayPlugin は、メニューの [**Widgets › GridViewer › Toggle cell overlay**](commands-widgets-gridviewer.md#grid.toggle_cell_overlay) で、プラグインごとに表示を切り替えられます。
- OverlayPlugin が入った拡張機能をインストールすると、[Plugin Manager Panel](panel-plugin-manager.md) の **Order** Tab に **Overlay Priority** が表示され、並ぶ順と重なる順を変更できます。
