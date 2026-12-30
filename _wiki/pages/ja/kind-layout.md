title: LayoutPlugin
lead: GridViewer Panel のレイアウトを増やすプラグインです。
alias: レイアウト 並べ方 配置 プラグイン

## 役割 {#role data-alias="役割 グループ サムネイル 配置 大きさ"}

LayoutPlugin は、「Viewer のサムネイルの表示を変えるもの」のグループに入る種類で、[GridViewer Panel](panel-grid.md) のサムネイルをどこに、どのサイズで並べるかを決めます。1 つの LayoutPlugin が、レイアウトを 1 つ加えます。

※ パネルの配置（画面レイアウト）とは別のものです。くわしくは「[画面レイアウトの変更](layout.md)」をご覧ください。

※ ほかの種類とグループについて、くわしくは「[種類の一覧](kinds.md)」をご覧ください。

## 使われる場所 {#where data-alias="GridViewer Layout メニュー Widgets"}

GridViewer Panel で使われます。オンになっている LayoutPlugin のレイアウトが、[メニュー](menu.md)の [**Widgets › GridViewer › Layout**](commands-widgets-gridviewer.md#layout) に並びます。

※ レイアウトの見た目について、くわしくは「[レイアウトを変更する](panel-grid.md#layout)」と「[additional_layout](extension-additional_layout.md)」をご覧ください。

![MultiSpan Tiling のレイアウトで、GridViewer Panel（右の ］ の範囲）にファイルを並べたところ](kind_layout)

## プラグインの使われ方 {#use data-alias="1 つ 選択 Layout Order 順番 Order 切り替え"}

GridViewer Panel のサムネイルは、選択した 1 つのレイアウトで並びます。初めは Justified です。

メニューに並ぶ順は、[Plugin Manager Panel](panel-plugin-manager.md) の **Order** Tab の **Layout Order** で変更できます。Wafer に組み込まれている Justified Plugin と Masonry Plugin は、いつも先頭に並ぶので、この一覧には表示されません。

![Plugin Manager Panel の Order Tab の Layout Order](kind_layout_order)

※ GridViewer Panel で右ボタンを押したままホイールクリックすると、並ぶ向きとレイアウトが順に切り替わります。くわしくは「[Widgets › GridViewer Commands](commands-widgets-gridviewer.md#grid.cycle_orientation)」をご覧ください。

※ **Order** Tab の使い方について、くわしくは「[プラグインの順番を変更する](panel-plugin-manager.md#order)」をご覧ください。

## この種類のプラグイン {#plugins data-alias="Justified Masonry Bento MultiSpan Tiling Spiral Partition 組み込み"}

| 名前 | 拡張機能 | 初期設定 | 概要 |
|---|---|---|---|
| Justified | 組み込み | いつもオン | 行の高さをそろえ、左右の端まで詰める |
| Masonry | 組み込み | いつもオン | 列の幅をそろえる |
| [Bento](extension-additional_layout.md#layout-bento) | [additional_layout](extension-additional_layout.md) | オン | 大小の枠を組み合わせる |
| [MultiSpan Grid](extension-additional_layout.md#layout-multi-span) | [additional_layout](extension-additional_layout.md) | オン | 縦横比と空いている場所に合わせて、1×1 から最大 3×3 のマスに入れる |
| [MultiSpan Tiling](extension-additional_layout.md#layout-multi-span-tiling) | [additional_layout](extension-additional_layout.md) | オン | 正方形と、正方形を 2 つつないだ形を組み合わせる |
| [Justified (Optimized)](extension-additional_layout.md#layout-optimized-justified) | [additional_layout](extension-additional_layout.md) | オフ | Justified と同じように並べ、行ごとの高さの違いを小さくする |
| [Partition (Aspect)](extension-additional_layout.md#layout-ratio-partition) | [additional_layout](extension-additional_layout.md) | オフ | 縦横比に合わせて大小に区切り、隙間なく並べる |
| [Spiral](extension-additional_layout.md#layout-spiral) | [additional_layout](extension-additional_layout.md) | オン | 黄金比のらせんの形に並べる |

※ どの LayoutPlugin も、拡張機能をインストールしなくても使えます。初期設定がオフのものは、Plugin Manager Panel でオンにします。くわしくは「[プラグインを有効にする](extensions.md#manager)」をご覧ください。
