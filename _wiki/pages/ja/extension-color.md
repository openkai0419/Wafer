title: color
lead: 使われている色で、ファイルを絞り込めます。ファイル名や撮影した日を覚えていなくても、色を手がかりに探せます。
alias: 色 カラー パレット 配色 色で探す 色検索 似た色 使いどころ

## 含まれているプラグイン {#plugins data-alias="プラグイン 種類 一覧"}

color には、次の 3 つのプラグインが含まれています。インストールしなくても使えます。

※ それぞれのオンとオフは、[Plugin Manager Panel](panel-plugin-manager.md) で切り替えられます。くわしくは「[プラグインを有効にする](extensions.md#manager)」をご覧ください。

| 種類 | 名前 |
|---|---|
| [CollectorPlugin](kind-collector.md) | [Color](#collector-color) |
| [DataPlugin](kind-key_value_panel.md) | [color_panel](#data-color-panel) |
| [FilterPlugin](kind-filter.md) | [Color](#filter-color) |

## CollectorPlugin {#collector data-alias="収集 記録 抽出"}

### Color {#collector-color data-default="オン" data-alias="代表色 おもな色 Palette"}

#### 概要 {#collector-color-summary}

ファイルに使われているおもな色を、[バックグラウンドの収集](metadata.md)で記録できるようにします。記録した色は、[color_panel Plugin](#data-color-panel) が [MetaViewer Panel](panel-meta-viewer.md) に色見本で表示し、[FilterPlugin の Color Plugin](#filter-color) が絞り込みに使います。

![FileViewer Panel のひまわりの写真と、MetaViewer Panel の color に並んだ、その写真のおもな 6 色](ext_color_collector)

#### できること {#collector-color-actions}

- 1 つのファイルにつき、初期設定で 6 色まで、広く使われている色から順に記録します。
- 動画は Windows のサムネイル、アニメーション画像は最初のコマから、色を記録します。
- 記録した色は、タグと同じく、中身が同じファイルすべてに付きます。くわしくは「[タグとメタデータを見分ける](metadata.md#kinds)」をご覧ください。
- [mapping](extension-mapping.md) もインストールすると、記録した色を使って、[Mapping Panel](panel-mapping.md) で色の近いファイルを近くに並べられます。

※ ZIP ファイルの中の画像の色は、1 枚ずつは記録されません。ZIP ファイルのサムネイルの色が、中のすべての画像に表示されます。

※ 記録する色の数は変更できます。くわしくは「[FilterPlugin の Color Plugin](#filter-color)」をご覧ください。

※ データベースごとに、収集に使うかを切り替えられます。くわしくは「[収集に使うプラグインを選ぶ](metadata.md#collectors)」をご覧ください。

## DataPlugin {#data data-alias="MetaViewer 色見本"}

### color_panel {#data-color-panel data-default="オン" data-alias="色見本 カラーコード コード Override selected color Add to color filter"}

#### 概要 {#data-color-panel-summary}

[MetaViewer Panel](panel-meta-viewer.md) の **color** のまとまりを、色見本で表示します。[FileViewer Panel](panel-content-viewer.md) に表示しているファイルのおもな色が並び、色をクリックすると、[Search Panel](panel-search.md) の Color の行にその色が加わり、その色に近い色が使われているファイルに絞り込まれます。

![MetaViewer Panel の color で青をクリックすると、Search Panel に Color の条件が加わり、GridViewer Panel が青の使われている写真に絞り込まれるところ。最後に × で条件を消している](ext_color_swatch)

#### できること {#data-color-panel-actions}

- 色にカーソルを合わせると、`#017DC5` のようなカラーコードが表示されます。
- 色をクリックすると、[Search Panel](panel-search.md) の Color の行にその色が加わります。Color の行が無いときや、オフの行しか無いときは、新しい行が加わります。どこまで近い色を含めるか（**Tolerance**）は 20% です。
- ＋ で加えたばかりの Color の行があるときは、初めの灰色が、クリックした色に置き換わります。
- 続けてほかの色をクリックすると、初期設定では、どれかの色が使われているファイルに絞り込まれます。
- 色を右クリックして **Add to color filter** を選択しても、クリックしたときと同じように色が加わります。

Search Panel の Color の行にある色を、[MetaViewer Panel](panel-meta-viewer.md) の色に置き換えるときは、次のように操作します。

1. Search Panel で、置き換えたい色の左の ≡ をクリックします。

    ※ 選択した色に青い枠が付きます。枠の付いた色の ≡ をクリックすると、枠が消えて選択が解除されます。

2. MetaViewer Panel で、新しい色を右クリックします。
3. **Override selected color** を選択します。

※ 色を選択していないときは、**No color selected in the Color filter** と表示されます。

※ Color の行について、くわしくは「[FilterPlugin の Color Plugin](#filter-color)」をご覧ください。

## FilterPlugin {#filter data-alias="絞り込み 検索 条件"}

### Color {#filter-color data-default="オン" data-alias="Tolerance 許容範囲 Pick search color Color Filter Options Match Palette count Add color OR AND"}

#### 概要 {#filter-color-summary}

[Search Panel](panel-search.md) に、色で絞り込む Color の行を加えられるようにします。色を指定すると、その色に近い色が使われているファイルに絞り込まれます。

![Search Panel の ＋ から Color を選択し、四角形の色を黄色に変更すると、黄色の使われている写真に絞り込まれるところ。Tolerance を 10% に下げると、より近い色の写真だけになる](ext_color_filter)

#### 追加されるもの {#filter-color-adds}

[Search Panel](panel-search.md) の ＋ のメニューに **Color** が加わります。選択すると Color の行が加わり、次の部品が左から並びます。

| 部品 | 動作 |
|---|---|
| 歯車 | **Color Filter Options** の画面を開く |
| ≡ | クリックすると、**Override selected color** で置き換える色として選択する。ドラッグすると、色を並べ替える |
| 色の四角形 | 色を指定する画面 **Pick search color** を開く。初めは灰色 |
| **Tolerance** | どこまで近い色を含めるかを、0〜100% で変更する。大きいほど離れた色も含める。初めは 20% |
| **Tolerance** の右の × | その色を消す |
| 右端の × | Color の行ごと消す |

#### できること {#filter-color-actions}

色を指定して絞り込むときは、次のように操作します。

1. [Search Panel](panel-search.md) のいちばん下の行の右の ＋ をクリックし、メニューから **Color** を選択します。
2. Color の行の、灰色の四角形をクリックします。
3. **Pick search color** の画面で、中央の四角形をクリックして明るさと鮮やかさを、外側の輪をクリックして色合いを指定します。
4. **OK** をクリックします。

指定した色に近い色が使われているファイルに絞り込まれます。

- 歯車（1）で開く **Color Filter Options** の画面の **Match**（2）で、どれかの色が使われているファイル（**OR**、初期設定）か、すべての色が使われているファイル（**AND**）かを選択できます。
- **Palette count**（3）で、1 つのファイルから記録する色の数を 1〜30 に変更できます。絞り込みには記録した色を使うので、数を増やすと、少ししか使われていない色でも探せます。
- 同じ画面の **Add color...**（4）で、Color の行に色を加えられます。
- ほかの条件と組み合わせられます。行の左端の **AND** は上の条件とのつなぎ方で、**Match** とは別の設定です。くわしくは「[条件を組み合わせる](search.md#combine)」をご覧ください。

![Search Panel の Color の行と、歯車で開く Color Filter Options の画面。1 は歯車、2 は Match、3 は Palette count、4 は Add color...](ext_color_options)

※ **Palette count** だけは、**Save** をクリックし、確認の画面でも **Save** をクリックすると変更されます。変更は、すべてのデータベースに反映されます。

※ 確認の画面では、**Delete existing Color data** と **Re-collect** に初めからチェックが付いています。そのまま **Save** をクリックすると、記録した色を消して、もう一度収集します。両方のチェックを外すと、記録した色はそのまま残ります。

※ [CollectorPlugin の Color Plugin](#collector-color) を収集に使わないデータベースでは、消した色はもう一度収集されません。くわしくは「[収集に使うプラグインを選ぶ](metadata.md#collectors)」をご覧ください。
