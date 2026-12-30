title: 操作の割り当て
lead: キーやマウスの操作に、メニューの項目（コマンド）を割り当てられます。

## マウスの操作に割り当てる {#mouse data-alias="マウス クリック ホイール ドラッグ ドロップ ボタン 割り当て Mouse Bindings Mouse Actions No Modifier DROP Drop Files on_conflict"}

1. [メニュー](menu.md)の [**Setting › Mouse Binding Window**](commands-setting.md#setting.mousebind) を選択する

    **Mouse Bindings** の画面が表示されます。

    ※ GridViewer Panel にカーソルを合わせて M キーを押しても表示されます。

2. 左の **Mouse Actions:** で、操作（動画では **WHEEL DOWN**）をクリックする
3. 右に並ぶボタンから、一緒に押すキーかマウスのボタン（動画では **Shift +**）をクリックする

    ※ 下へスクロールすると、**Shift +**・**Ctrl +**・**Alt +** があります。**★ No Modifier** はほかに何も押さないとき、**RIGHT +** などはそのボタンを押したままのときです。

4. 表示されたメニューで、割り当てるコマンド（動画では [**Widgets › FileViewer › Next File**](commands-widgets-fileviewer.md#fv.next_file)）をクリックする

    ※ 項目の右の四角形のボタンで、オプションを付けて割り当てられます（このページの「オプションを付けて割り当てる」）。

5. **OK** をクリックする

その操作で、割り当てたコマンドが、カーソルを合わせているパネルで実行されます。

※ **Mouse Actions:** の **LEFT DRAG** などはドラッグ、**DROP** はほかのアプリからのドロップです。これらの操作に割り当てるコマンドは手順 4 のメニューには並ばず、**Override** で加えたパネルの行にだけ並びます（ドラッグは **GridView**（GridViewer Panel）・**ImageView**（画像を表示している FileViewer Panel）の行、ドロップは **GridView** の行。このページの「パネルごとに割り当てを変える」）。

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

    ※ 項目の右の四角形のボタンで、オプションを付けて割り当てられます（このページの「オプションを付けて割り当てる」）。

6. **Key Bindings** の画面の **OK** をクリックする

押したキーで、そのコマンドが実行されます。動画では、R キーを押すと GridViewer Panel のファイルがソートされます。

※ キーは、GridViewer Panel・[FileViewer Panel](panel-content-viewer.md)・[Mapping Panel](panel-mapping.md) にカーソルを合わせているときに効きます。文字の入力欄に入力している間は効きません。

※ 初期設定の割り当ては、コマンドのページの「初期設定の割り当て」の列にあります（例：「[Widgets › GridViewer Commands](commands-widgets-gridviewer.md)」）。

※ メニューを表示するには、手順 5 のメニューの **Widgets › Menus** にあるコマンドを選択します（一覧は「[Widgets › Menus Commands](commands-widgets-menus.md)」）。

![Key Bindings の画面の Add New で R キーに Cycle Sort By を割り当て、R キーでファイルがソートされるところ](bind_key)

## コマンドから、割り当てたキーを探す {#find data-alias="探す 検索 調べる どのキー Search Command None (Unset)"}

1. **Key Bindings** の画面（[メニュー](menu.md)の [**Setting › Key Binding Window**](commands-setting.md#setting.keybind)）の **Search Command** をクリックする
2. 表示されたメニューで、コマンド（動画では [**Widgets › FileViewer › Next File**](commands-widgets-fileviewer.md#fv.next_file)）をクリックする

画面の右に、そのコマンドを割り当てたキーの枠（キーの組み合わせ 1 つ分の割り当ての表示）だけが並びます。

※ 元に戻すには、もう一度 **Search Command** をクリックし、メニューのいちばん上の **None (Unset)** をクリックします。割り当ては消えません。

※ **Search Command** で絞り込んでいる間も、画面にはその表示が出ません。

※ **Mouse Bindings** の画面には **Search Command** はありません。

![Key Bindings の画面の Search Command で Next File を選択して Down キーの枠だけにし、None (Unset) で元に戻すところ](bind_search)

## キーで割り当てを絞り込む {#filter data-alias="絞り込み 一覧 キー 組み合わせ Modifier Key Main Key (All) (None) Ctrl Control"}

1. **Key Bindings** の画面（[メニュー](menu.md)の [**Setting › Key Binding Window**](commands-setting.md#setting.keybind)）の **Modifier Key** の一覧で、ほかのキーと一緒に押すキー（動画では **Control**（Ctrl キー））をクリックする

    右に、そのキーを使う割り当ての枠だけが並びます。

2. **Main Key** の一覧で、キー（動画では **C**）をクリックする

右に、選択した 2 つのキーの組み合わせ（動画では Control+C）の枠だけが並びます。

※ 両方の一覧で **(All)** をクリックすると、すべての割り当てが並びます。**Modifier Key** の **(None)** では、ほかのキーを押さずに 1 つのキーだけを押す割り当てが並びます。

※ 一覧には、割り当てのあるキーだけが並びます。

※ **Search Command**（このページの「コマンドから、割り当てたキーを探す」）で絞り込んでいる間は、一覧で選択したキーのうち、そのコマンドの枠だけが並びます。両方の一覧を **(All)** にしても、そのコマンドの枠だけです。割り当てがあるのに枠が並ばないときは、両方の一覧の **(All)** と、**Search Command** のメニューの **None (Unset)** をクリックします。

※ 割り当てのコマンドを変えるときは、右に表示された枠の **Command** ボタンをクリックし、表示されたメニューでコマンドをクリックして、**Key Bindings** の画面の **OK** をクリックします。

![Key Bindings の画面で Modifier Key の Control、Main Key の C をクリックして Control+C の枠だけにし、(All) で元に戻すところ](bind_filter)

## オプションを付けて割り当てる {#options data-alias="オプション 四角形 ボタン Apply 使い分け step 10 個先 Next File ドロップ"}

オプションを付けずに割り当てたコマンドは、メニューで保存したオプション（「[メニューの使い方](menu.md#options)」の **Save**）で実行されます。オプションを付けて割り当てると、その操作のときだけ、別のオプションで実行されます。変えなかった項目も含め、オプションの画面の値がすべて割り当てに保存されるので、メニューで保存し直しても変わりません。

オプションは、コマンドを選択するメニューで、項目の右の四角形のボタンから付けます。動画では、↓ キーで 1 つ先へ進む **Next File** を、10 個先へ進むようにして Ctrl + ↓ キーに割り当てます。

1. **Key Bindings** の画面（[メニュー](menu.md)の [**Setting › Key Binding Window**](commands-setting.md#setting.keybind)）の **Add New** をクリックする

    **Key Input** の画面が表示されます。

2. 割り当てるキー（動画では Ctrl + ↓）を押し、**OK** をクリックする
3. 表示されたメニューで、コマンド（動画では [**Widgets › FileViewer › Next File**](commands-widgets-fileviewer.md#fv.next_file)）の右の四角形のボタンをクリックする

    オプションの画面が表示されます。

4. オプションを変更し（動画では、**step**（進むファイルの数）を 10 にする）、**Apply** をクリックする

    オプションの画面とメニューが閉じ、右に、付けたオプションを表示した枠が加わります。

    ※ 割り当てるときのオプションの画面には、**Execute**・**Save** の代わりに **Apply** があります。

5. **Key Bindings** の画面の **OK** をクリックする

その操作では、付けたオプションでコマンドが実行されます。動画の例では、Ctrl + ↓ キーで 10 個先のファイルへ進みます。↓ キーだけなら、これまでどおり 1 つ先へ進みます。

※ **Mouse Bindings** の画面でも、コマンドを選択するメニューの四角形のボタンで同じように付けられます。

※ ドロップ用のコマンド（[**Drop Files (Copy)**](commands-no-menu.md#grid.drop_files_copy) など）は、メニュー（「[メニューの使い方](menu.md)」）から実行するコマンドではないので、オプションを **Save** できず、付けずに割り当てると初期値で実行されます。初期値と違う動きにするときは、割り当てるときに付けます。これらは **Mouse Bindings** の画面で **Override** から加えた行に並びます（このページの「パネルごとに割り当てを変える」）。

![Key Bindings の画面で Ctrl + ↓ キーに、step を 10 にした Next File を割り当て、そのキーで 10 個先のファイルへ進むところ](bind_option)

## パネルごとに割り当てを変える {#override data-alias="パネルごと 別のコマンド 上書き Override GridView ImageView VideoView AnimatedView MappingView ドロップ Drop Files on_conflict overwrite"}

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

※ ドラッグ用・ドロップ用のコマンドは、**Mouse Bindings** の画面で **Override** から加えた行にだけ並びます。たとえば、**Mouse Actions:** で **DROP** をクリックし、**Ctrl +** の右の **Override** で **GridView** を加えます。その行のボタンで表示されたメニューで、[**Drop Files (Copy)**](commands-no-menu.md#grid.drop_files_copy) の右の四角形のボタンで、オプションの **on_conflict**（同じ名前のファイルがあるとき）を **overwrite**（上書き）にして割り当てると、Ctrl を押しながら GridViewer Panel にドロップしたときは、コピー先に同じ名前のファイルがあっても、確認せずに上書きします。

![Key Bindings の画面で Space キーの Override から VideoView を加え、Play/Pause を割り当てるところ](bind_override)

## 割り当てを消す {#delete data-alias="消す 削除 外す 解除 初期設定 元に戻す Delete Reset to Defaults None (Unset) Cancel"}

1. **Key Bindings** の画面（[メニュー](menu.md)の [**Setting › Key Binding Window**](commands-setting.md#setting.keybind)）の **Main Key** の一覧で、消すキーをクリックする
2. 右に表示された枠の **Delete** をクリックする
3. **OK** をクリックする

そのキーには、何も割り当てられなくなります。

※ **Reset to Defaults** をクリックすると、すべてのキーの割り当てが初期設定に戻ります（**OK** をクリックすると反映されます）。**Cancel** をクリックすると、画面での変更はすべて取り消されます。

※ マウスの割り当ては、コマンドを選択するメニューのいちばん上の **None (Unset)** で消します。**Mouse Bindings** の画面の **Reset to Defaults** は、左で選択している操作だけを初期設定に戻します。

![Key Bindings の画面で 1 キーを選択し、Delete で割り当てを消すところ](bind_delete)
