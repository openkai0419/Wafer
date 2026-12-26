title: SortPlugin
lead: ファイルをソートする基準を増やすプラグインです。
alias: ソート 並べ替え 順番 並び順 プラグイン

## 役割 {#role data-alias="役割 グループ クエリ ソート 基準"}

SortPlugin は、「Viewer のクエリを増やすもの」のグループに入る種類で、ファイルをどの順に並べるかを決めます。1 つの SortPlugin が、名前・サイズ・日時などの基準を 1 つ加えます。

※ ほかの種類とグループについて、くわしくは「[種類の一覧](kinds.md)」をご覧ください。

## 使われる場所 {#where data-alias="Search Panel ⇅ Query Sort By WebUI"}

[Search Panel](panel-search.md) の ⇅ のメニューの **Sort** に、使える基準が並びます。[メニュー](menu.md)の [**Query › Sort By**](commands-query.md#sort-by) にも、同じ基準が並びます。選択すると、[GridViewer Panel](panel-grid.md) のファイルがその基準で並びます。

[WebUI](webui-browse.md) のソートの一覧からも選択できます。

※ ソートする手順について、くわしくは「[ファイルをソートする](search.md#sort)」をご覧ください。

![Search Panel の ⇅ をクリックしたところ。上の Sort に基準が並び、下の Order で昇順か降順かを選択する](kind_sort)

## プラグインの使われ方 {#use data-alias="1 つ 選択 Ascending Descending 昇順 降順 Cycle Sort By"}

表示しているファイルは、選択した 1 つの基準で並びます。昇順（**Ascending**）か降順（**Descending**）かは、基準とは別に選択します（**None** と **Random** では、どちらでも変わりません）。昇順では、日時は古い順、サイズは小さい順に並びます。

※ [メニュー](menu.md)の [**Query › Cycle Sort By**](commands-query.md#qry.cycle_sort) を選択すると、次の基準へ順に切り替わります。

※ ZIP ファイルの中のファイルの並び方は、[**Query › Contained Order**](commands-query.md#contained-order) で変更できます。

## この種類のプラグイン {#plugins data-alias="None Path Name Modified Created Size Collected Random 名前順 日付順 サイズ順 ランダム 組み込み"}

今ある SortPlugin は、すべて Wafer に組み込まれています。表は ⇅ のメニューの順です。

| 名前 | 拡張機能 | 初期設定 | 概要 |
|---|---|---|---|
| None | 組み込み | いつもオン | ソートしない |
| Path | 組み込み | いつもオン | フォルダの場所とファイル名の順。サブフォルダの中のファイルは、サブフォルダの名前の順の位置に、まとまって並ぶ |
| Name | 組み込み | いつもオン | どのフォルダにあるかに関係なく、ファイル名の順 |
| Modified | 組み込み | いつもオン | 更新日時の順 |
| Created | 組み込み | いつもオン | 作成日時の順 |
| Size | 組み込み | いつもオン | ファイルサイズの順 |
| Collected | 組み込み | いつもオン | Wafer がファイルを最初に登録した日時の順 |
| Random | 組み込み | いつもオン | 検索し直すたびに変わる、ばらばらの順 |

※ Path と Name では、名前の中の数字を大きさで比べます。昇順では、photo_2 が photo_10 より前に並びます。
