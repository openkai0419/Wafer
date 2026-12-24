title: フォルダの追加
lead: ソースフォルダ（Wafer に追加したフォルダ）の一覧と、バックグラウンドで収集したファイルの情報は、データベースに保存されます。フォルダを追加しても、ファイルがコピー・移動されることはありません。

## フォルダを追加する {#add data-alias="追加 登録 フォルダを開く 読み込み Add Folder"}

1. [Toolbar Panel](panel-toolbar.md) の **Add Folder** ボタンをクリックする

    フォルダを選択する画面が表示されます。

2. 追加するフォルダを選択する
3. **フォルダーの選択** をクリックする

選択したフォルダが、ソースフォルダとして [Folder Tree Panel](panel-folder-tree.md) のいちばん上の階層に並び、収集が始まります。

※ Folder Tree Panel でフォルダをクリックすると、そのフォルダのファイルが [GridViewer Panel](panel-grid.md) に表示されます。くわしくは「[検索・絞り込み](search.md#folder)」をご覧ください。

※ [メニュー](menu.md)の [**Widgets › FolderTree › Add Folder**](commands-widgets-foldertree.md#ft.add_folder) を選択しても追加できます。

![Toolbar Panel の Add Folder ボタン](folder_add)

## 収集の進み具合を確認する {#progress data-alias="収集 バックグラウンド 進み具合 進捗 スキャン インデックス 状況 バー"}

収集はバックグラウンドで進み、そのあいだもほかの操作を続けられます。収集中は、Toolbar Panel で上下 2 段に並んだボタンの間に、細いバーが表示されます。バーにカーソルを合わせると、収集した件数と全体の件数が表示されます。

※ 収集される情報について、くわしくは「[ファイル情報の収集](metadata.md)」をご覧ください。

![収集中に Toolbar Panel に表示されるバー](collecting)

## ソースフォルダを外す {#remove data-alias="ソースフォルダ 親フォルダ 追加したフォルダ ルート ルートフォルダ 外す 削除 取り消す Remove from view"}

1. Folder Tree Panel で、外すソースフォルダを右クリックする
2. メニューの **Remove from view** を選択する
3. 確認の画面の **Remove** をクリックする

ソースフォルダが外れ、そのファイルは GridViewer Panel に表示されなくなります。

※ 収集した情報は消えます。パソコン上のフォルダとファイルは削除されません。もう一度追加すると、収集し直されます。

※ 同じメニューの **Delete** を選択すると、パソコン上のフォルダが中のファイルごとごみ箱へ移動します。

![Folder Tree Panel でソースフォルダ Camera を右クリックし、Remove from view と Remove で外すところ](folder_remove)

## 一部のフォルダを除外する {#ignore data-alias="サブフォルダ 子フォルダ 中のフォルダ 一部 除外 無視 隠す Ignore this folder"}

1. Folder Tree Panel で、ソースフォルダの中の除外するフォルダを右クリックする
2. メニューの **Ignore this folder** を選択する
3. 確認の画面の **Ignore** をクリックする

そのフォルダが収集の対象から外れて Folder Tree Panel から消え、中のファイルは GridViewer Panel に表示されなくなります。

除外は、次の手順で解除できます。

1. [メニュー](menu.md)の [**Widgets › Database Manager**](commands-widgets.md#setting.database_manager) を選択する

    [Database Manager Panel](panel-database-manager.md) が表示されます。

    ※ 初めは、Folder Tree Panel のプルダウンで選択しているデータベースが、**Databases** で選択されています。ほかのデータベースの除外を解除するときは、**Databases** でそのデータベースを選択します。

2. **Ignored Folders** で、除外を解除するフォルダを選択する
3. **Ignored Folders** の下の － をクリックする
4. **Save** をクリックする

そのフォルダが Folder Tree Panel に戻り、中のファイルがもう一度収集されて GridViewer Panel に表示されます。

※ 除外すると、そのフォルダのファイルについて収集した情報は消えます。パソコン上のフォルダとファイルは削除されません。

※ Folder Tree Panel のメニューの **Delete** は除外ではなく、パソコン上のフォルダを中のファイルごとごみ箱へ移動します。

![Folder Tree Panel でソースフォルダの中の 2026 Summer を右クリックし、Ignore this folder と Ignore で除外してから、Database Manager Panel の Ignored Folders で選択し、－ と Save で解除するところ](folder_ignore)

## Database Manager Panel で変更する {#manager data-alias="DatabaseManager データベースマネージャー 管理 除外の解除 解除 パターン 拡張子 Source Folders Ignored Folders Ignore Patterns Database Manager"}

1. [メニュー](menu.md)の [**Widgets › Database Manager**](commands-widgets.md#setting.database_manager) を選択する

    [Database Manager Panel](panel-database-manager.md) が表示されます。

2. **Databases** で、変更するデータベースを選択する

    ※ データベースは、初めは 1 つだけです。

3. **Source Folders**（1）か **Ignored Folders**（2）の下の ＋ をクリックする

    ※ － は、選択したフォルダを外します。行をダブルクリックすると、別のフォルダに置き換えられます。

4. 表示された画面で、追加するか除外するフォルダを選択する
5. **フォルダーの選択** をクリックする
6. **Save**（4）をクリックする

ソースフォルダ（**Source Folders**）と除外したフォルダ（**Ignored Folders**）の変更が反映されます。

※ **Ignored Folders** から外したフォルダは、もう一度収集されます。**Source Folders** から外したフォルダの情報は消えます。

※ **Ignore Patterns**（3）の ＋ で \*.tmp や \*cache\* のようなパターンを加えると、パスがパターンに合うファイルを除外できます。

※ **Save** の前に **Revert** をクリックすると、変更が取り消されます。

![Database Manager Panel。1 は Source Folders、2 は Ignored Folders、3 は Ignore Patterns、4 は Save](db_manager)

## データベースを使い分ける {#database data-alias="データベース 追加 新しい 分ける 複数 組み合わせ 切り替え 選択 プルダウン 削除 消す Create New Create Delete"}

データベースごとに別々のソースフォルダを追加できるので、仕事用と趣味用のようにデータベースを使い分けられます。データベースの ＋・－ と、データベースを切り替えるプルダウンは、Folder Tree Panel のいちばん下にあります。

データベースは、次の手順で追加できます。

1. データベースの ＋ をクリックする

    **Create New** の画面が表示されます。

2. 新しいデータベースの名前を入力する
3. **Create** をクリックする

新しいデータベースが追加され、表示がそのデータベースに切り替わります。

※ 新しいデータベースには、ソースフォルダがありません。**Add Folder** で追加したフォルダは、プルダウンで選択しているデータベースのソースフォルダになります。

プルダウンで別のデータベースを選択すると、表示がそのデータベースのフォルダとファイルに切り替わります。

データベースは、次の手順で削除できます。

1. プルダウンで、削除するデータベースを選択する
2. データベースの － をクリックする
3. 確認の画面の **Delete** をクリックする

選択していたデータベースが削除されます。

※ 削除すると、そのデータベースのソースフォルダの一覧と収集した情報が消えます。パソコン上のフォルダとファイルは削除されません。

※ データベースが 1 つだけのときは削除できません。

![Folder Tree Panel のいちばん下の ＋ でデータベース Work を追加し、プルダウンで Photos に切り替えてから、Work を選択して － で削除するところ](folder_db)
