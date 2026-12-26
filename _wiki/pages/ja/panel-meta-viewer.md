title: MetaViewer Panel
lead: FileViewer Panel に表示しているファイルの情報を表示します。タグやメタデータを付けて、検索に使うこともできます。

<figure class="full">
<div class="shot"><img data-themed src="media/panels.webp" srcset="media/panels@2x.webp 2x" width="992" height="690" alt="Viewer の画面。1 Toolbar Panel、2 Folder Tree Panel、3 Search Panel、4 GridViewer Panel、5 FileViewer Panel、6 MetaViewer Panel"></div>
<figcaption><span><i class="n">1</i><a href="panel-toolbar.md">Toolbar Panel</a></span><span><i class="n">2</i><a href="panel-folder-tree.md">Folder Tree Panel</a></span><span><i class="n">3</i><a href="panel-search.md">Search Panel</a></span><span><i class="n">4</i><a href="panel-grid.md">GridViewer Panel</a></span><span><i class="n">5</i><a href="panel-content-viewer.md">FileViewer Panel</a></span><span><i class="n">6</i><b>MetaViewer Panel</b></span></figcaption>
</figure>

## ファイルの情報を見る {#view data-alias="見る 情報 まとまり file source tag meta 折りたたむ 名前 サイズ 日時 collected by 印 緑 青 歯車 更新 再読み込み Reload metadata"}

[GridViewer Panel](panel-grid.md) でファイルをダブルクリックすると、[FileViewer Panel](panel-content-viewer.md) に表示され、その情報がこのパネルに並びます。

情報は、まとまりごとに上から並びます。まとまりの名前（1）をクリックすると、折りたたみ／展開できます。**tag**・**meta** などのまとまりには、名前の下に検索欄（2）があります。

- **file**：ファイルの名前と場所、縦横比などです。
- **source**：サイズ、作成・更新日時、情報を収集したプラグインなどです。
- **tag**・**meta**：自分で追加したタグとメタデータです。追加するまで表示されません。
- そのほか：プラグインが収集した情報などです。まとまりの名前は、**color** のようなプラグインの名前です。

右上のボタンは、左から次のとおりです。

- 歯車：記録する項目を選択する [Metadata Filter Panel](panel-metadata-filter.md) を表示します。
- 回転矢印のアイコン：記録した情報を読み込み直して表示します。ファイルからの収集はやり直しません。
- ＋：タグ・メタデータを追加します。

※ タグとメタデータの違いと、まとまりの名前の左の印について、くわしくは「[タグとメタデータを見分ける](metadata.md#kinds)」をご覧ください。

![MetaViewer Panel。1 はまとまりの名前、2 は検索欄](meta_view)

## 項目を探す {#find data-alias="探す 検索 絞り込む 検索欄 強調 Search key or value"}

検索欄のあるまとまりでは、検索欄（**Search key or value…**）に文字を入力すると、項目名か値にその文字を含む行だけが表示されます。合った文字は強調されます。

※ 大文字と小文字は区別されません。

※ 長い値は初めの 1000 文字まで表示されます。検索すると、続きの部分にある文字も見つかり、その前後が表示されます。全文は、行をダブルクリックすると表示できます。

![MetaViewer Panel の検索欄に文字を入力すると、その文字を含む行だけが表示され、合った文字が強調されるところ](mviewer_search)

## タグ・メタデータを追加・変更する {#edit data-alias="追加 編集 変更 タグ メタデータ Add tag or metadata Edit metadata Type Key Value Save Revert Lock"}

右上の ＋ をクリックすると、タグ・メタデータを追加できます。行をダブルクリックして表示される画面で、**Key** の項目名と **Value** の値を変更できます。

※ 追加と変更の手順について、くわしくは「[タグ・メタデータを追加する](metadata.md#add)」と「[値を変更する・上書きされないようにする](metadata.md#edit)」をご覧ください。

※ 同じ項目名のタグがすでにあるときは、項目名の後ろに「_2」のような番号が付きます。項目名を変更するときや、メタデータどうしでも同じです。

※ 検索欄のあるまとまりの右下の ＋ では、そのまとまりに項目を追加できます。

! プラグインのまとまりに追加した項目は、そのプラグインの情報を消すと、いっしょに消えて元に戻せません。**Lock** しておくと残ります。

※ 右上の ＋ で項目名に「.」を入れると、その前の文字がまとまりの名前になります。たとえば trip.place は、**trip** のまとまりに place として並びます。

※ 追加した項目は、[Search Panel](panel-search.md) でファイルの検索に使えます。くわしくは「[項目を選択して文字で検索する](search.md#text)」をご覧ください。

![MetaViewer Panel の ＋ から、Key に flower、Value に tulip を入力して追加すると、tag のまとまりに並ぶところ](meta_add)

## 行のメニュー {#row-menu .stack data-alias="右クリック コピー ロック 削除 Copy key Copy value Copy row Edit Lock Unlock Delete"}

**tag**・**meta** など、検索欄のあるまとまりの行を右クリックすると、次のメニューが表示されます。

| 項目 | 動作 |
|---|---|
| **Copy key**・**Copy value**・**Copy row** | 項目名・値・その両方をコピー |
| **Edit…** | 項目名と値を変更する画面を表示（ダブルクリックと同じ） |
| **Lock**・**Unlock** | 収集し直しても上書きされず、削除もできないようにする／元に戻す |
| **Delete…** | 項目を消す |

![MetaViewer Panel の tag の行を右クリックし、メニューを表示したところ](mviewer_menu)

※ **Lock** した行には、橙の錠の印が付きます。

※ 項目を消す手順と、消える範囲について、くわしくは「[タグ・メタデータを消す](metadata.md#delete)」をご覧ください。

## file・source のメニュー {#file-menu data-alias="右クリック コピー Copy row as JSON Copy preview text Copy single value Open value viewer JSON 全文"}

**file**・**source** のまとまりでは、行と行のすき間を右クリックすると、次のメニューが表示されます。項目名や値の上と、値の右の空いている所を右クリックしたときは、ドラッグで選択しておいた文字をコピーするメニューになります。

| 項目 | 動作 |
|---|---|
| **Copy row as JSON (full)** | まとまりのすべての項目を、JSON（項目名と値を並べる書き方）の形でコピー |
| **Copy preview text** | まとまりのすべての項目を、表示どおりの文字でコピー |
| **Copy single value…** | 項目を 1 つ選択して、その値をコピー |
| **Open value viewer…** | 項目を 1 つ選択して、値の全文を別の画面で表示 |

## 色で絞り込む {#color data-alias="色 色見本 color クリック 似た色 近い色 Tolerance"}

**color** のまとまりの色をクリックすると、[Search Panel](panel-search.md) の **Color** の行にその色が加わり、近い色が使われているファイルに絞り込まれます。

※ **Color** の行が無いときや、**Enabled** をオフにして灰色になった行しか無いときは、新しい行が加わります。

※ 色を右クリックしたときのメニューなど、くわしくは「[color](extension-color.md#data-color-panel)」をご覧ください。

![MetaViewer Panel の color で青をクリックすると、Search Panel に Color の条件が加わり、GridViewer Panel が青の使われている写真に絞り込まれるところ。最後に × で条件を消している](ext_color_swatch)
