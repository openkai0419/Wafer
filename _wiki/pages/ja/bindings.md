title: 操作の割り当て
lead: キーやマウスの操作に、メニューの項目（コマンド）を割り当てられます。

## 今の割り当てを確かめる {#check data-alias="確認 調べる 一覧 キー ショートカット 割り当て 空いている Search Command"}

[GridViewer Panel](panel-grid.md) などを右クリックして表示したメニューでは、項目の右に、そのパネルで効くキーが表示されます。初期設定の割り当ては、コマンドのページの「初期設定の割り当て」の列にもあります（例：「[Widgets › GridViewer Commands](commands-widgets-gridviewer.md)」）。

※ [Toolbar Panel](panel-toolbar.md) のボタンから表示したメニューには、キーが表示されません。マウスの割り当ては、どのメニューにも表示されません。**Mouse Bindings**・**Key Bindings** の画面で確かめます（このページの「マウスの操作に割り当てる」「キーに割り当てる」）。

※ **Key Bindings** の画面（[メニュー](menu.md)の [**Setting › Key Binding Window**](commands-setting.md#setting.keybind)）の **Search Command** をクリックし、表示されたメニューでコマンドをクリックすると、**Main Key** の一覧が、そのコマンドを割り当てたキーだけになります。

![GridViewer Panel を右クリックして表示したメニュー。項目の右に、割り当てたキーが表示される](bind_menu)

## マウスの操作に割り当てる {#mouse data-alias="マウス クリック ホイール ドラッグ ドロップ ボタン 割り当て Mouse Bindings Mouse Actions No Modifier DROP Drop Files on_conflict"}

1. [メニュー](menu.md)の [**Setting › Mouse Binding Window**](commands-setting.md#setting.mousebind) を選択する

    **Mouse Bindings** の画面が表示されます。

    ※ GridViewer Panel にカーソルを合わせて M キーを押しても表示されます。

2. 左の **Mouse Actions:** で、操作（動画では **WHEEL DOWN**）をクリックする
3. 右に並ぶボタンから、一緒に押すキーかマウスのボタン（動画では **Shift +**）をクリックする

    ※ 下へスクロールすると、**Shift +**・**Ctrl +**・**Alt +** があります。**★ No Modifier** はほかに何も押さないとき、**RIGHT +** などはそのボタンを押したままのときです。

4. 表示されたメニューで、割り当てるコマンド（動画では [**Widgets › FileViewer › Next File**](commands-widgets-fileviewer.md#fv.next_file)）をクリックする

    ※ 項目の右の四角形のボタンでオプションを指定し、**Apply** をクリックすると、そのオプションで割り当てられます。たとえば **DROP**（ほかのアプリからのドロップ）の **Drop Files (Copy)** の **on_conflict** を **overwrite** にすると、同じ名前のファイルがあっても、確かめずに上書きします。オプションの画面について、くわしくは「[メニューの使い方](menu.md#options)」をご覧ください。

5. **OK** をクリックする

その操作で、割り当てたコマンドが、カーソルを合わせているパネルで実行されます。

※ **Mouse Actions:** の **LEFT DRAG** などはドラッグ、**DROP** はほかのアプリからのドロップです。これらを選んだときは、手順 4 のメニューに、ドラッグ用・ドロップ用のコマンドだけが並びます。

![Mouse Bindings の画面で WHEEL DOWN の Shift + に Next File を割り当てるところ](bind_mouse)

## キーに割り当てる {#key data-alias="キー キーボード ショートカット 割り当て 追加 Key Bindings Key Input Add New Command Modifier Key Main Key"}

1. メニューの [**Setting › Key Binding Window**](commands-setting.md#setting.keybind) を選択する

    **Key Bindings** の画面が表示されます。

    ※ GridViewer Panel にカーソルを合わせて K キーを押しても表示されます。

2. **Add New** をクリックする

    **Key Input** の画面が表示されます。

3. 割り当てるキー（動画では R）を押す

    ※ キーは 2 つまで同時に押せます（Ctrl + R など）。

4. **OK** をクリックする

    コマンドを選択するメニューが表示されます。

5. 割り当てるコマンド（動画では [**Query › Cycle Sort By**](commands-query.md#qry.cycle_sort)）をクリックする

    ※ 項目の右の四角形のボタンでオプションを指定し、**Apply** をクリックすると、そのオプションで割り当てられます。

6. **Key Bindings** の画面の **OK** をクリックする

押したキーで、そのコマンドが実行されます。動画では、R キーを押すと GridViewer Panel のファイルがソートされます。

※ キーは、GridViewer Panel・[FileViewer Panel](panel-content-viewer.md)・[Mapping Panel](panel-mapping.md) にカーソルを合わせているときに効きます。文字の入力欄に入力している間は効きません。

※ すでに割り当てのあるキーのコマンドを変えるときは、**Main Key** の一覧でそのキーをクリックし、右に表示された枠の **Command** をクリックします。

※ メニューを表示する操作を割り当てるときは、「[Widgets › Menus Commands](commands-widgets-menus.md)」のコマンドを選択します。

![Key Bindings の画面の Add New で R キーに Cycle Sort By を割り当て、R キーでファイルがソートされるところ](bind_key)

## パネルごとに割り当てを変える {#override data-alias="パネルごと 別のコマンド 上書き Override GridView ImageView VideoView AnimatedView MappingView"}

同じキーやマウスの操作を、パネルによって別のコマンドにできます。

1. **Key Bindings** の画面（[メニュー](menu.md)の [**Setting › Key Binding Window**](commands-setting.md#setting.keybind)）の **Main Key** の一覧で、変えるキー（動画では **Space**）をクリックする
2. 右に表示された枠の **Override** をクリックする
3. 表示されたメニューで、パネルの種類（動画では **VideoView**）をクリックする

    ※ **GridView** は GridViewer Panel、**ImageView**・**VideoView**・**AnimatedView** は画像・動画・アニメーション画像を表示している FileViewer Panel、**MappingView** は Mapping Panel です。

4. 加わった行の **VideoView** のボタンをクリックする
5. 表示されたメニューで、割り当てるコマンド（動画では [**Widgets › Video › Play/Pause**](commands-widgets-video.md#vview.toggle_pause)）をクリックする
6. **OK** をクリックする

そのパネルでだけ、別のコマンドが実行されます。ほかのパネルでは、**Command** の下に表示されているコマンドのままです。

※ **Mouse Bindings** の画面でも、各ボタンの右の **Override** で同じようにできます。

![Key Bindings の画面で Space キーの Override から VideoView を加え、Play/Pause を割り当てるところ](bind_override)

## 割り当てを消す {#delete data-alias="消す 削除 外す 解除 初期設定 元に戻す Delete Reset to Defaults None (Unset) Cancel"}

1. **Key Bindings** の画面（[メニュー](menu.md)の [**Setting › Key Binding Window**](commands-setting.md#setting.keybind)）の **Main Key** の一覧で、消すキーをクリックする
2. 右に表示された枠の **Delete** をクリックする
3. **OK** をクリックする

そのキーには、何も割り当てられなくなります。

※ **Reset to Defaults** をクリックすると、すべてのキーの割り当てが初期設定に戻ります（**OK** をクリックすると反映されます）。**Cancel** をクリックすると、画面での変更はすべて取り消されます。

※ マウスの割り当ては、コマンドを選択するメニューのいちばん上の **None (Unset)** で消します。**Mouse Bindings** の画面の **Reset to Defaults** は、左で選択している操作だけを初期設定に戻します。

![Key Bindings の画面で 1 キーを選択し、Delete で割り当てを消すところ](bind_delete)
