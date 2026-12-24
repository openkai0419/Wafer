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

![Toolbar Panel の Add Folder ボタンをクリックし、フォルダを選択する画面で Camera を選択して フォルダーの選択 をクリックすると、Folder Tree Panel に Camera が並ぶところ](folder_add)

## 収集の進み具合を確認する {#progress data-alias="収集 バックグラウンド 進み具合 進捗 スキャン インデックス 状況 バー"}

収集はバックグラウンドで進み、そのあいだもほかの操作を続けられます。収集中は、Toolbar Panel で上下 2 段に並んだボタンの間に、細いバーが表示されます。バーにカーソルを合わせると、収集した件数と全体の件数が表示されます。

※ 収集される情報について、くわしくは「[ファイル情報の収集](metadata.md)」をご覧ください。

![収集中に Toolbar Panel に表示されるバー](collecting)

## フォルダを外す・除外する {#remove data-alias="ソースフォルダ 親フォルダ 追加したフォルダ ルート ルートフォルダ 外す 削除 取り消す Remove from view サブフォルダ 子フォルダ 中のフォルダ 一部 除外 無視 隠す 除外の解除 解除 Ignore this folder"}

ソースフォルダは、Wafer から外せます。ソースフォルダの中のフォルダは、除外すると収集されなくなります。

1. Folder Tree Panel で、外すか除外するフォルダを右クリックする
2. 表示されたメニューで、ソースフォルダなら **Remove from view**、その中のフォルダなら **Ignore this folder** を選択する
3. 確認の画面の **Remove** か **Ignore** をクリックする

    ※ 外すか除外すると、そのフォルダのファイルについて収集した情報は消えます。パソコン上のフォルダとファイルは削除されません。外したソースフォルダは、もう一度追加すると収集し直されます。

そのフォルダが Folder Tree Panel から消え、中のファイルは GridViewer Panel に表示されなくなります。

除外は、次の手順で解除できます。

1. [メニュー](menu.md)の [**Widgets › Database Manager**](commands-widgets.md#setting.database_manager) を選択する

    [Database Manager Panel](panel-database-manager.md) が表示されます。

    ※ データベースが複数あるときは、**Databases** で、除外を解除するフォルダのあるデータベースを選択します。初めは、Folder Tree Panel のいちばん下のプルダウンで選択しているデータベースが選択されています。

2. **Ignored Folders**（除外したフォルダの一覧）で、除外を解除するフォルダを選択する
3. **Ignored Folders** の下の － をクリックする
4. **Save** をクリックする

そのフォルダが Folder Tree Panel に戻り、中のファイルがもう一度収集されて GridViewer Panel に表示されます。

※ フォルダを右クリックしたときのメニューの [**Delete**](commands-file.md#file.delete) は、外す・除外とは別の操作です。パソコン上のフォルダを、中のファイルごとごみ箱へ移動します。

![Folder Tree Panel で、ソースフォルダ Camera の中の 2026 Summer を Ignore this folder と Ignore で除外し、Database Manager Panel の Ignored Folders で選択して － と Save で解除してから、Camera を Remove from view と Remove で外すところ](folder_out)

## Database Manager Panel で変更する {#manager data-alias="DatabaseManager データベースマネージャー 管理 除外の解除 解除 パターン 拡張子 Source Folders Ignored Folders Ignore Patterns Database Manager"}

Database Manager Panel では、**Source Folders**（ソースフォルダの一覧）と **Ignored Folders**（除外したフォルダの一覧）をまとめて変更できます。

1. [メニュー](menu.md)の [**Widgets › Database Manager**](commands-widgets.md#setting.database_manager) を選択する

    [Database Manager Panel](panel-database-manager.md) が表示されます。

    ※ データベースが複数あるときは、**Databases** で、変更するデータベースを選択します。初めは、Folder Tree Panel のいちばん下のプルダウンで選択しているデータベースが選択されています。

2. **Source Folders** か **Ignored Folders** の下の ＋ をクリックする

    フォルダを選択する画面が表示されます。

    ※ － は、**Source Folders** では選択したフォルダを外し、**Ignored Folders** では除外を解除します。行をダブルクリックすると、フォルダを選択する画面が表示され、その行のフォルダを別のフォルダに替えられます。

3. 追加するか除外するフォルダを選択する
4. **フォルダーの選択** をクリックする
5. **Save** をクリックする

変更が、Folder Tree Panel に反映されます。

※ 除外を解除したフォルダは、もう一度収集されます。外したソースフォルダは、収集した情報が消えます。

※ **Ignore Patterns** の ＋ をクリックし、表示された画面に \*.tmp や \*cache\* のようなパターンを入力して **Save** をクリックすると、パスがパターンに合うファイルを除外できます。

※ **Save** の前に **Revert** をクリックすると、変更が取り消されます。

![Database Manager Panel で Source Folders の ＋ をクリックし、フォルダを選択する画面で Camera を選択して フォルダーの選択 をクリックしてから、Save をクリックするところ](db_manager)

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
