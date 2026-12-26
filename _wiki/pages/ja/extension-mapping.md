title: mapping
lead: 似ているファイルが近くに集まるように、ファイルを 1 枚のマップに並べます。色・タグ・日付などの近いファイルを、まとめて見つけて整理できます。
alias: マッピング マップ 地図 似ている 類似 クラスタ グループ 散布図 分類 整理 UMAP 使いどころ

## 含まれているプラグイン {#plugins data-alias="プラグイン 種類 一覧"}

mapping には、次の 4 つのプラグインが含まれています。

※ インストールしたあと、データベースごとに 1 回、マップを使う準備をします。くわしくは「[マップを使う準備をする](panel-mapping.md#setup)」をご覧ください。

| 種類 | 名前 |
|---|---|
| [ParserPlugin](kind-parser.md) | [Mapping](#parser-mapping) |
| [PanelPlugin](kind-panel.md) | [Mapping](#panel-mapping) |
| [CommandPlugin](kind-command.md) | [Selection](#command-selection)<br>[Widgets › Mapping](#command-widgets-mapping) |

## インストールするもの {#install data-alias="scikit-learn umap-learn fast_hdbscan"}

インストールすると、次のものが自動でダウンロードされます。

| 名前 | 種類 | 取得元 | 使いみち |
|---|---|---|---|
| umap-learn | Python パッケージ | PyPI | 似ているファイルが近くなるように位置を決める |
| fast_hdbscan | Python パッケージ | PyPI | 近くに集まったファイルをグループに分ける |
| scikit-learn | Python パッケージ | PyPI | タグや文章を数に置き換えて比べ、似ているファイルを探す |

※ インストールの方法は「[拡張機能のインストール](extensions.md#install)」をご覧ください。

## ParserPlugin {#parser data-alias="収集 記録 位置"}

### Mapping {#parser-mapping data-default="オン" data-alias="学習 位置 mapping.2d バックグラウンド Collectors"}

#### 概要 {#parser-mapping-summary}

似ているファイルが近くなるように、ファイルのマップ上の位置を、[バックグラウンドの収集](metadata.md)で計算できるようにします。計算した位置は、[Mapping Panel](panel-mapping.md) にファイルを並べるときに使われます。

#### できること {#parser-mapping-actions}

- [Mapping Panel](panel-mapping.md) の **Settings** Tab で、色やタグなどの比べる項目を選択し、**Save and Retrain** をクリックすると、データベースのファイルの位置を計算します。
- あとから追加したファイルや、内容を変更したファイルの位置も、自動で計算します。

※ 先に、Plugin Manager Panel の **Collectors** Tab で、使うデータベースを選択します。くわしくは「[マップを使う準備をする](panel-mapping.md#setup)」をご覧ください。

## PanelPlugin {#panel data-alias="画面 マップ"}

### Mapping {#panel-mapping data-default="オン" data-alias="マップ グループ 色 似ている"}

#### 概要 {#panel-mapping-summary}

似ているファイルを近くに並べる [Mapping Panel](panel-mapping.md) を加えます。

![Mapping Panel の Map Tab。色の近い写真どうしが近くに集まり、グループごとに色分けされている](mapping_screen)

#### できること {#panel-mapping-actions}

- ファイルを 1 つクリックすると、近くに集まった同じグループのファイルを、まとめて選択できます。選択したファイルは、GridViewer Panel と同じように、コピーやマークができます。
- 似ているかを比べる項目を選択できます。色・タグ・フォルダのほか、日付やサイズの近さや、AI 生成画像のプロンプトのような文章でも比べられます。
- 選択したファイルだけのマップを作って、細かい違いを見られます。元のマップにも戻せます。

## CommandPlugin {#command data-alias="コマンド メニュー"}

### Selection {#command-selection data-default="オン" data-alias="Selection/Mapping Add Set Remove"}

#### 概要 {#command-selection-summary}

[GridViewer Panel](panel-grid.md) などで選択したファイルを、[Mapping Panel](panel-mapping.md) の **Map** Tab に並べられるようにします。**Map** Tab には、並べたファイルだけが表示されます。

#### 追加されるもの {#command-selection-adds}

[メニュー](menu.md)の [**Selection**](commands-selection.md) から、次の 3 つの項目を選択できます。

| ラベル | 項目 |
|---|---|
| Mapping | [Mapping › Add](commands-selection.md#mapping.add)<br>[Mapping › Set](commands-selection.md#mapping.set)<br>[Mapping › Remove](commands-selection.md#mapping.remove) |

#### できること {#command-selection-actions}

- [Set](commands-selection.md#mapping.set) で、選択したファイルをマップに並べられます。前に並べたファイルとは入れ替わります。
- [Add](commands-selection.md#mapping.add) で、前に並べたファイルを残したまま、選択したファイルを足せます。
- [Remove](commands-selection.md#mapping.remove) で、選択したファイルをマップから外せます。ファイルは消えません。

※ マップに並ぶのは、1 つのデータベースのファイルです。別のデータベースのファイルを **Add** で足すと、前に並べたファイルと入れ替わります。

### Widgets › Mapping {#command-widgets-mapping data-default="オン" data-alias="Widgets/Mapping"}

#### 概要 {#command-widgets-mapping-summary}

[Mapping Panel](panel-mapping.md) のファイルの選択と、マップの表示を、メニューや割り当てたキーで操作できるようにします。

#### 追加されるもの {#command-widgets-mapping-adds}

[メニュー](menu.md)の [**Widgets › Mapping**](commands-widgets-mapping.md) から、次の 9 つの項目を選択できます。

| ラベル | 項目 |
|---|---|
| Mapping | [Select All](commands-widgets-mapping.md#mapping.select_all)<br>[Frame Selection](commands-widgets-mapping.md#mapping.frame_selection)<br>[Map Selection Only](commands-widgets-mapping.md#mapping.drill_down)<br>[Back](commands-widgets-mapping.md#mapping.drill_up)<br>[Recompute](commands-widgets-mapping.md#mapping.recompute)<br>[Show Thumbnails](commands-widgets-mapping.md#mapping.toggle_thumbnails)<br>[Larger Images](commands-widgets-mapping.md#mapping.image_scale_up)<br>[Smaller Images](commands-widgets-mapping.md#mapping.image_scale_down)<br>[Select Whole Groups](commands-widgets-mapping.md#mapping.selection_mode) |

#### できること {#command-widgets-mapping-actions}

- [Frame Selection](commands-widgets-mapping.md#mapping.frame_selection) で、選択したファイルがすべて見えるように、マップの位置と倍率を合わせられます。
- [Map Selection Only](commands-widgets-mapping.md#mapping.drill_down) で、選択したファイルだけのマップを作り、[Back](commands-widgets-mapping.md#mapping.drill_up) で 1 つ前のマップに戻せます。
- [Larger Images](commands-widgets-mapping.md#mapping.image_scale_up)・[Smaller Images](commands-widgets-mapping.md#mapping.image_scale_down) で、サムネイルの大きさを変更できます。
- [Select Whole Groups](commands-widgets-mapping.md#mapping.selection_mode) で、クリックしたときに、グループごとに選択するか、1 つずつ選択するかを切り替えられます。
- [Recompute](commands-widgets-mapping.md#mapping.recompute) で、ファイルの情報を読み直して、マップに並べ直せます。あとから位置が決まったファイルも、マップに入ります。
