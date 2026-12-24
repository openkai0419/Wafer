title: フォルダの追加
lead: 追加したフォルダと、バックグラウンドで収集したファイルの情報はデータベースに保存されます。ファイルのコピーや移動はしません。

## フォルダを追加する {#add data-alias="追加 登録 フォルダを開く 読み込み Add Folder"}

1. [Toolbar Panel](panel-toolbar.md) の **Add Folder** ボタンをクリックする

    フォルダを選択する画面が表示されます。

2. 追加するフォルダを選択する
3. **フォルダーの選択** をクリックする

追加したフォルダ（親フォルダ）が [Folder Tree Panel](panel-folder-tree.md) のいちばん上の階層に並び、収集が始まります。

※ Folder Tree Panel でフォルダをクリックすると、そのフォルダのファイルが [GridViewer Panel](panel-grid.md) に表示されます。くわしくは「[検索・絞り込み](search.md#folder)」をご覧ください。

※ [メニュー](menu.md)の [**Widgets › FolderTree › Add Folder**](commands-widgets-foldertree.md#ft.add_folder) を選択しても追加できます。

![Toolbar Panel の Add Folder ボタン](folder_add)

## 収集の進み具合を確認する {#progress data-alias="収集 バックグラウンド 進み具合 進捗 スキャン インデックス 状況 バー 反映 監視"}

収集はバックグラウンドで進み、そのあいだもほかの操作を続けられます。収集中は、Toolbar Panel の、上下 2 段に並んだボタンの間に細いバーが表示されます。バーにカーソルを合わせると、収集した件数と全体の件数が表示されます。

※ エクスプローラーなどでフォルダの中のファイルを追加・変更すると、自動で収集し直されます。

※ 収集される情報について、くわしくは「[ファイル情報の収集](metadata.md)」をご覧ください。

![収集中に Toolbar Panel に表示されるバー](collecting)

## 親フォルダを外す {#remove data-alias="親フォルダ 追加したフォルダ ルート 外す 削除 取り消す Remove from view"}

1. Folder Tree Panel で、親フォルダ（追加したフォルダ）を右クリックする
2. メニューの **Remove from view** を選択する
3. 確認の画面の **Remove** をクリックする

親フォルダが外れ、そのファイルは GridViewer Panel に表示されなくなります。

※ 収集した情報は消えます。パソコン上のフォルダとファイルは削除されません。もう一度追加すると、収集し直されます。

※ 同じメニューの **Delete** を選択すると、パソコン上のフォルダが中のファイルごとごみ箱へ移動します。

![Folder Tree Panel で親フォルダ Camera を右クリックし、Remove from view と Remove で外すところ](folder_remove)

## 一部のフォルダを除外する {#ignore data-alias="サブフォルダ 子フォルダ 中のフォルダ 一部 除外 無視 隠す Ignore this folder"}

1. Folder Tree Panel で、親フォルダの中の除外するフォルダを右クリックする
2. メニューの **Ignore this folder** を選択する
3. 確認の画面の **Ignore** をクリックする

そのフォルダが収集の対象から外れ、そのファイルは GridViewer Panel に表示されなくなります。

※ 収集した情報は消えます。パソコン上のフォルダとファイルは削除されません。除外の解除は、このページの「Database Manager Panel で変更する」で行います。

※ 同じメニューの **Delete** を選択すると、パソコン上のフォルダが中のファイルごとごみ箱へ移動します。

![Folder Tree Panel で親フォルダの中の 2026 Summer を右クリックし、Ignore this folder と Ignore で除外するところ](folder_ignore)

## Database Manager Panel で変更する {#manager data-alias="DatabaseManager データベースマネージャー 管理 除外の解除 解除 パターン 拡張子 Source Folders Ignored Folders Ignore Patterns Database Manager"}

1. [メニュー](menu.md)の [**Widgets › Database Manager**](commands-widgets.md#setting.database_manager) を選択する

    [Database Manager Panel](panel-database-manager.md) が表示されます。

2. **Databases** で、変更するデータベースを選択する

    ※ データベースは、追加しなければ 1 つだけです。

3. **Source Folders**（1）か **Ignored Folders**（2）の下の ＋ をクリックする

    ※ － は、選択したフォルダを外します。行をダブルクリックすると、別のフォルダに置き換えられます。

4. 表示された画面でフォルダを選択する
5. **Save**（4）をクリックする

追加したフォルダ（**Source Folders**）と除外したフォルダ（**Ignored Folders**）の変更が反映されます。

※ **Ignored Folders** から外したフォルダは、もう一度収集されます。**Source Folders** から外したフォルダの情報は消えます。

※ **Ignore Patterns**（3）の ＋ で \*.tmp や \*cache\* のようなパターンを加えると、パスがパターンに合うファイルを除外できます。

※ **Save** の前に **Revert** をクリックすると、変更が取り消されます。

![Database Manager Panel。1 は Source Folders、2 は Ignored Folders、3 は Ignore Patterns、4 は Save](db_manager)

## データベースを追加する {#database data-alias="データベース 追加 新しい 分ける 複数 組み合わせ Create New Create"}

1. Folder Tree Panel のいちばん下の ＋ をクリックする

    **Create New** の画面が表示されます。

2. 新しいデータベースの名前を入力する
3. **Create** をクリックする

新しいデータベースが追加され、表示がそのデータベースに切り替わります。

※ フォルダはデータベースごとに追加するので、仕事用と趣味用のようにフォルダの組み合わせを分けられます。

![Folder Tree Panel のいちばん下の ＋](folder_db_add)

## データベースを切り替える {#switch data-alias="データベース 切り替え 選択 プルダウン"}

Folder Tree Panel のいちばん下の、＋・－ の右のプルダウンでデータベースを選択すると、表示がそのデータベースのフォルダとファイルに切り替わります。

![Folder Tree Panel のいちばん下のデータベースのプルダウン](folder_db_switch)

## データベースを削除する {#delete-database data-alias="データベース 削除 消す Delete"}

1. Folder Tree Panel のいちばん下のプルダウンで、削除するデータベースを選択する
2. － をクリックする
3. 確認の画面の **Delete** をクリックする

選択していたデータベースが削除されます。

※ データベースに追加したフォルダの一覧と収集した情報が消えます。パソコン上のフォルダとファイルは削除されません。

※ データベースが 1 つだけのときは削除できません。

![Folder Tree Panel のいちばん下の －](folder_db_delete)
