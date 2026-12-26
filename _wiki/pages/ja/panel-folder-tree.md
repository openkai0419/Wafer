title: Folder Tree Panel
lead: ソースフォルダ（Wafer に追加したフォルダ）と、その中のフォルダが並びます。フォルダを選択すると、中のファイルが GridViewer Panel に表示されます。

<figure class="full">
<div class="shot"><img data-themed src="media/panels.webp" srcset="media/panels@2x.webp 2x" width="992" height="690" alt="Viewer の画面。1 Toolbar Panel、2 Folder Tree Panel、3 Search Panel、4 GridViewer Panel、5 FileViewer Panel、6 MetaViewer Panel"></div>
<figcaption><span><i class="n">1</i><a href="panel-toolbar.md">Toolbar Panel</a></span><span><i class="n">2</i><b>Folder Tree Panel</b></span><span><i class="n">3</i><a href="panel-search.md">Search Panel</a></span><span><i class="n">4</i><a href="panel-grid.md">GridViewer Panel</a></span><span><i class="n">5</i><a href="panel-content-viewer.md">FileViewer Panel</a></span><span><i class="n">6</i><a href="panel-meta-viewer.md">MetaViewer Panel</a></span></figcaption>
</figure>

## フォルダを選択する {#select data-alias="選択 えらぶ 複数 表示 切り替え 解除 すべてのファイル サブフォルダ Include Subfolders"}

フォルダをクリックすると、その中のファイルが [GridViewer Panel](panel-grid.md) に表示されます。Ctrl + クリックで、ほかのフォルダを選択に追加できます。Shift + クリックでは、間のフォルダもまとめて選択できます。

フォルダの無い所をクリックすると、選択が解除され、データベース全体のファイルが表示されます。

※ 中のフォルダのファイルも一緒に表示されます。[メニュー](menu.md)の **Query › Include Subfolders** をオフにすると、選択したフォルダに直接入っているファイルだけになります。くわしくは「[Query Commands](commands-query.md#qry.toggle_include_subfolders)」をご覧ください。

※ GridViewer Panel・FileViewer Panel・Mapping Panel のどれかにカーソルを合わせて W・S キーを押すと同じ階層の前・次のフォルダ、A・D キーを押すと上・下の階層のフォルダを選択できます。Folder Tree Panel にカーソルを合わせたときは効きません。くわしくは「[Widgets › FolderTree Commands](commands-widgets-foldertree.md#ft.next_folder)」をご覧ください。

※ ソースフォルダの追加と、フォルダを外す・除外する方法について、くわしくは「[フォルダの追加](folders.md)」をご覧ください。

![Folder Tree Panel でフォルダをクリックし、Ctrl + クリックでもう 1 つ選択して、両方のファイルを GridViewer Panel に表示するところ](search_folder)

## 中のフォルダを表示する {#expand data-alias="展開 折りたたむ 開く 閉じる 矢印 サブフォルダ 子フォルダ すべて まとめて Shift"}

フォルダの左の矢印をクリックすると、中のフォルダが展開されます。もう一度クリックすると、折りたたまれます。

Shift + 矢印をクリックすると、その中のすべてのフォルダをまとめて展開／折りたたみできます。

※ フォルダが多くて展開が続いているときは、もう一度 Shift + 矢印をクリックすると、展開が止まり、折りたたまれます。

![Folder Tree Panel で Trips の矢印をクリックして展開／折りたたみし、Shift + クリックで、中のすべてのフォルダを展開するところ](ftree_expand)

## フォルダの名前を変更する {#rename data-alias="名前 変更 リネーム rename F2"}

1. 名前を変更するフォルダを選択する
2. F2 キーを押す
3. 新しい名前を入力する
4. Enter キーを押す

パソコン上のフォルダの名前も変わります。

! ソースフォルダ（いちばん上の階層のフォルダ）の名前は、エクスプローラーでも変更しないでください。Wafer がそのフォルダのファイルを見つけられなくなります。変更してしまったときは、ソースフォルダを外さずに、エクスプローラーで元の名前に戻してから、[メニュー](menu.md)の [**Process › Restart All**](commands-process.md#win.restart_all) を選択します。

※ フォルダをダブルクリックするか、選択しているフォルダをもう一度クリックしても、名前を変更できます。

※ 名前を入力している間に Esc キーを押すと、変更を取り消せます。

![Folder Tree Panel で Flowers をクリックして選択し、F2 キーを押して、Garden と入力して名前を変更するところ](ftree_rename)

## フォルダへファイルをコピー・移動する {#drop data-alias="ドラッグ ドロップ D&D 移動 コピー 整理 エクスプローラー Drop Files Copy Move"}

1. GridViewer Panel やエクスプローラーのファイルを、Folder Tree Panel のフォルダへドラッグ＆ドロップする

    **Drop Files** の画面が表示されます。

    ※ Folder Tree Panel のフォルダを、ほかのフォルダへドラッグ＆ドロップすることもできます。

2. **Copy**（コピー）か **Move**（移動）を選択する
3. **OK** をクリックする

ファイルが、ドロップした先のフォルダにコピー・移動されます。

※ 初めは **Copy** が選択されています。次からは、前に選択したほうが選択されています。

※ 同じ名前のファイルやフォルダがあるときの扱いについて、くわしくは「[メニューにないコマンド](commands-no-menu.md#grid.drop_files_copy)」をご覧ください。

## フォルダのメニュー {#folder-menu data-alias="右クリック コンテキストメニュー フォルダ用 Reveal in Explorer Copy Path Recollect Files in Folder Remove from view Ignore this folder 新しいフォルダ"}

フォルダを右クリックすると、そのフォルダの操作が並んだメニューが表示されます。

![Folder Tree Panel で 2025 を右クリックし、メニューを表示したところ](ftree_menu)

| 項目 | 動作 |
|---|---|
| [**Reveal in Explorer**](commands-file.md#file.show_explorer) | エクスプローラーでフォルダを表示 |
| [**Shell Context Menu**](commands-file.md#file.shell_context_menu) | エクスプローラーで右クリックしたときのメニューを表示 |
| [**Copy Path(s)**](commands-file.md#file.copy_path) | フォルダのパス（場所を表す文字）をコピー |
| [**Cut**](commands-file.md#file.cut)・[**Copy**](commands-file.md#file.copy) | フォルダを中のファイルごと切り取り・コピー |
| [**Delete**](commands-file.md#file.delete) | フォルダを中のファイルごとごみ箱へ移動 |
| [**Paste here**](commands-file.md#file.paste) | 切り取り・コピーしたファイルやフォルダを、フォルダの中に貼り付け |
| [**New Folder here**](commands-file.md#file.new_folder) | フォルダの中に新しいフォルダを作成 |
| [**Select FolderTree**](commands-selection.md#file.select_path) | フォルダを選択し、中のフォルダを展開 |
| [**Recollect**](commands-selection.md#recollect-selected-folder) | フォルダと、その中のフォルダにあるファイルの情報を収集し直す |
| [**Files in Folder**](commands-widgets-foldertree.md#ft.files.cut_direct) | フォルダの中のファイルをまとめて切り取り・コピー |
| [**Remove from view**](folders.md#remove)<br>（ソースフォルダのとき） | ソースフォルダを Wafer から外す |
| [**Ignore this folder**](folders.md#remove)<br>（中のフォルダのとき） | フォルダを Wafer から除外する |

※ 複数のフォルダを選択し、そのどれかを右クリックすると、選択したすべてのフォルダが対象になります。ただし、**Reveal in Explorer**・**Paste here**・**New Folder here**・**Remove from view** の対象は、右クリックしたフォルダだけです。

## データベースを切り替える {#database data-alias="データベース 切り替え プルダウン 追加 削除 Create New"}

Folder Tree Panel のいちばん下のプルダウンで、表示するデータベースを切り替えます。左の ＋ で新しいデータベースを追加し、－ で選択しているデータベースを削除できます。

※ 追加と削除の手順、削除したときに消えるものについて、くわしくは「[フォルダの追加](folders.md#database)」をご覧ください。

![Folder Tree Panel のいちばん下の ＋ でデータベース Work を追加し、プルダウンで Photos に切り替えてから、Work を選択して － で削除するところ](folder_db)

## マウスとキーボードの操作 {#keys data-alias="ショートカット 操作 マウス キーボード 一覧 F2 Shift Ctrl"}

<details markdown="1">
<summary>初期設定の操作一覧</summary>

| 操作 | 動作 |
|---|---|
| クリック | フォルダを選択 |
| Ctrl + クリック | 選択に追加／選択を解除 |
| Shift + クリック | 間のフォルダもまとめて選択 |
| フォルダの無い所をクリック | 選択をすべて解除 |
| 矢印をクリック | 展開／折りたたみ |
| Shift + 矢印をクリック | 中のすべてのフォルダを展開／折りたたみ |
| ダブルクリック<br>選択しているフォルダをクリック<br>F2 キー | フォルダの名前を変更 |
| ドラッグ＆ドロップ | ファイルやフォルダを、ドロップした先のフォルダへコピー・移動 |
| 右クリック | フォルダのメニューを表示 |
| W キー・S キー<br>（GridViewer・FileViewer・Mapping Panel の上で） | 同じ階層の前・次のフォルダを選択 |
| A キー・D キー<br>（GridViewer・FileViewer・Mapping Panel の上で） | 上・下の階層のフォルダを選択 |

</details>
