title: FilterPlugin
lead: ファイルを絞り込む条件の種類を増やすプラグインです。
alias: フィルター 絞り込み 検索 条件 プラグイン

## 役割 {#role data-alias="役割 グループ クエリ 条件 絞り込み"}

FilterPlugin は、「Viewer のクエリを増やすもの」のグループに入る種類で、[Search Panel](panel-search.md) に条件の行を加えます。1 つの FilterPlugin が、文字・日時・色などの条件を 1 種類加えます。

※ ほかの種類とグループについて、くわしくは「[種類の一覧](kinds.md)」をご覧ください。

## 使われる場所 {#where data-alias="Search Panel ＋ メニュー 行"}

Search Panel のいちばん下の行の右の ＋ をクリックすると、オンになっている FilterPlugin の条件がメニューに並びます。選択すると、その条件の行が加わります。[GridViewer Panel](panel-grid.md) には、行の条件を組み合わせて絞り込んだファイルが表示されます。

※ 行に並ぶ入力欄やボタンは、条件の種類によって違います。条件を加える手順について、くわしくは「[条件を組み合わせる](search.md#combine)」をご覧ください。

※ [Folder Manager Panel](panel-folder-manager.md#rule) のルールの **Query** でも、同じ ＋ のメニューから使えます。

![Search Panel の ＋ をクリックしたところ。使える条件がメニューに並ぶ](kind_filter)

## プラグインの使われ方 {#use data-alias="Filter Order 順番 Order 並び AND OR NOT 複数"}

いくつもの FilterPlugin を、一緒に使えます。同じ種類の条件の行も、いくつでも加えられます。加えた行は、**AND**・**OR**・**NOT** でつなぎます。

メニューに並ぶ順は、[Plugin Manager Panel](panel-plugin-manager.md) の **Order** Tab の **Filter Order** で変更できます。Wafer に組み込まれている Text Plugin と Mark Plugin は、いつも先頭に並ぶので、この一覧には表示されません。

![Plugin Manager Panel の Order Tab の Filter Order](kind_filter_order)

※ **Order** Tab の使い方について、くわしくは「[プラグインの順番を変更する](panel-plugin-manager.md#order)」をご覧ください。

## この種類のプラグイン {#plugins data-alias="Text Mark Datetime Regex Color 文字 マーク 日時 正規表現 色 組み込み"}

| 名前 | 拡張機能 | 初期設定 | 概要 |
|---|---|---|---|
| Text | 組み込み | いつもオン | 文字による検索。Search Panel に初めからある行 |
| Mark | 組み込み | いつもオン | [マーク](commands-selection.md#mark)を付けたファイルの絞り込み |
| [Datetime](extension-additional_filters.md#filter-date-range) | [additional_filters](extension-additional_filters.md) | オン | 更新日時・作成日時などの範囲による絞り込み |
| [Regex](extension-additional_filters.md#filter-regex) | [additional_filters](extension-additional_filters.md) | オン | 正規表現による検索 |
| [Color](extension-color.md#filter-color) | [color](extension-color.md) | オン | 使われている色による絞り込み |

※ どの FilterPlugin も、拡張機能をインストールしなくても使えます。
