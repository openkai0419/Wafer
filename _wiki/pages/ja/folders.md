title: フォルダの追加
lead: 追加したフォルダと、バックグラウンドで収集したファイルの情報はデータベースに保存されます。ファイルのコピーや移動はしません。

## フォルダを追加する {#add data-alias="追加 登録 フォルダを開く 読み込み Add Folder"}

[Toolbar Panel](panel-toolbar.md) の **Add Folder** ボタンをクリックします。フォルダを選択する画面が開くので、追加するフォルダを選択します。追加したフォルダ（親フォルダ）は [Folder Tree Panel](panel-folder-tree.md) のいちばん上の階層に並びます。Folder Tree Panel でフォルダをクリックすると、そのフォルダから収集したファイルが [GridViewer Panel](panel-grid.md) に表示されます。くわしくは「[検索・絞り込み](search.md#folder)」をご覧ください。

※ [メニュー](menu.md)の [**Widgets › FolderTree › Add Folder**](commands-widgets-foldertree.md#ft.add_folder) を選択すると、同じように追加できます。

![Toolbar Panel の Add Folder ボタン](folder_add)

## 収集の進み具合を確認する {#progress data-alias="収集 バックグラウンド 進み具合 進捗 スキャン インデックス 状況 バー 反映 監視"}

収集はバックグラウンドで自動で進みます。そのあいだもほかの操作を続けられます。収集中は Toolbar Panel のアイコンボタンの並びのすぐ上に、細いバーが表示されます。バーにカーソルを合わせると、収集した件数と全体の件数が表示されます。

エクスプローラーなどでフォルダの中のファイルを追加・変更すると、自動で収集し直されます。

※ 収集される情報について、くわしくは「[ファイル情報の収集](metadata.md)」をご覧ください。

![収集中に Toolbar Panel に表示されるバー](collecting)

## 親フォルダを外す・一部のフォルダを除外する {#remove data-alias="親フォルダ 追加したフォルダ ルート 外す 削除 取り消す サブフォルダ 子フォルダ 中のフォルダ 一部 除外 無視 隠す Remove from view Ignore this folder"}

Folder Tree Panel で親フォルダ（追加したフォルダ）を右クリックし、メニューの **Remove from view**（1）を選択すると、親フォルダを外せます。親フォルダの中のフォルダを右クリックし、メニューの **Ignore this folder**（2）を選択すると、そのフォルダを収集の対象から除外できます。どちらも確認の画面が表示されるので、**Remove** か **Ignore** をクリックします。

外したフォルダと除外したフォルダのファイルは GridViewer Panel に表示されなくなり、収集した情報は消えます。パソコン上のフォルダとファイルは削除されません。

※ 外した親フォルダをもう一度追加すると、収集し直されます。除外の解除は [Database Manager Panel](panel-database-manager.md) で行います。

※ 同じメニューの **Delete** を選択すると、パソコン上のフォルダが中のファイルごとごみ箱へ移動します。

![Folder Tree Panel で親フォルダを右クリックしたときのメニューと、その中のフォルダを右クリックしたときのメニュー](folder_menus)

## Database Manager Panel で変更する {#manager data-alias="DatabaseManager データベースマネージャー 管理 除外の解除 解除 パターン 拡張子 Source Folders Ignored Folders Ignore Patterns Database Manager"}

[メニュー](menu.md)の [**Widgets › Database Manager**](commands-widgets.md#setting.database_manager) を選択すると、[Database Manager Panel](panel-database-manager.md) が表示されます。**Databases** の一覧で選択したデータベースについて、フォルダの追加・除外・除外の解除と、親フォルダを外す操作をまとめて行えます。

**Source Folders**（1）は追加したフォルダ、**Ignored Folders**（2）は除外したフォルダの一覧です。一覧の下の ＋ をクリックするとフォルダを選択する画面が開き、選択したフォルダが一覧に加わります。一覧でフォルダを選択して － をクリックすると、一覧から外れます。

**Ignore Patterns**（3）では、パスがパターンに合うファイルを除外します。＋ をクリックし、\*.tmp や \*cache\* のようなパターンを入力してください。

変更は **Save**（4）をクリックすると反映されます。**Ignored Folders** から外したフォルダは、もう一度収集されます。**Source Folders** から外したフォルダと、パターンに合うファイルについて収集した情報は消えます。

※ **Save** の前に **Revert** をクリックすると、変更が取り消されます。

※ **Source Folders**・**Ignored Folders**・**Ignore Patterns** の行をダブルクリックすると、フォルダやパターンを変更できます。

![Database Manager Panel](db_manager)

## データベースを切り替える {#database data-alias="データベース 切り替え 分ける 複数 追加 削除 組み合わせ"}

データベースを切り替えると、仕事用と趣味用のようにフォルダの組み合わせを切り替えられます。Folder Tree Panel のいちばん下の ＋（1）をクリックし、名前を入力します。新しいデータベースが追加され、切り替わります。－（2）をクリックし、確認の画面で **Delete** をクリックすると、選択中のデータベースが削除されます。＋・－の右のプルダウン（3）でデータベースを選択すると切り替わります。

※ データベースを削除すると、そこに登録したフォルダの一覧と収集した情報が消えます。パソコン上のフォルダとファイルは削除されません。

※ データベースが 1 つだけのときは削除できません。

![Folder Tree Panel のいちばん下のデータベースの追加・削除のボタンと切り替えのプルダウン](folder_db)
