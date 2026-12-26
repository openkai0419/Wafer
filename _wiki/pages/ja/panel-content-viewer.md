title: FileViewer Panel
lead: GridViewer Panel でダブルクリックしたファイルを、大きく表示します。画像を拡大したり、スライドショーで続けて表示したりできます。

<figure class="full">
<div class="shot"><img data-themed src="media/panels.webp" srcset="media/panels@2x.webp 2x" width="992" height="690" alt="Viewer の画面。1 Toolbar Panel、2 Folder Tree Panel、3 Search Panel、4 GridViewer Panel、5 FileViewer Panel、6 MetaViewer Panel"></div>
<figcaption><span><i class="n">1</i><a href="panel-toolbar.md">Toolbar Panel</a></span><span><i class="n">2</i><a href="panel-folder-tree.md">Folder Tree Panel</a></span><span><i class="n">3</i><a href="panel-search.md">Search Panel</a></span><span><i class="n">4</i><a href="panel-grid.md">GridViewer Panel</a></span><span><i class="n">5</i><b>FileViewer Panel</b></span><span><i class="n">6</i><a href="panel-meta-viewer.md">MetaViewer Panel</a></span></figcaption>
</figure>

## 次・前のファイルを表示する {#next data-alias="前後 次 前 送る 戻る 矢印 キー クリック 切り替え 並び順 List Mode Sync Fixed Directory"}

FileViewer Panel の右半分をクリックすると次のファイル、左半分をクリックすると前のファイルが表示されます。↓ キーと ↑ キーでも切り替えられます。

ファイルは、[GridViewer Panel](panel-grid.md) に並んでいる順に表示されます。同じフォルダのファイルだけを順に表示するには、[メニュー](menu.md)の **Widgets › FileViewer › List Mode** で **Directory** を選択してから、GridViewer Panel でファイルをダブルクリックします。GridViewer Panel の順に戻すには、**Sync** を選択します。

※ キーは、FileViewer Panel にカーソルを合わせて押します。

※ **List Mode** の項目について、くわしくは「[Widgets › FileViewer Commands](commands-widgets-fileviewer.md#list-mode)」をご覧ください。

※ メニューの [**Widgets › FileViewer › Open Contained Files as List**](commands-widgets-fileviewer.md#fv.open_contained_files_as_list) をオンにすると、ZIP ファイルをダブルクリックして表示したとき、続けて中のファイルも 1 つずつ表示できます。初期設定ではオフです。拡張機能 [zip](extension-zip.md) が必要です。

![FileViewer Panel の右半分と左半分をクリックして次・前のファイルを表示したところ](next)

## 画像を拡大・移動する {#zoom data-alias="拡大 縮小 ズーム 移動 ドラッグ ホイール 倍率 元に戻す Zoom In Out Fit In View"}

ホイールを回すと、カーソルの位置を中心に画像を拡大・縮小できます。拡大した画像は、ドラッグして動かせます。

メニューの [**Widgets › FileViewer › Fit In View**](commands-widgets-fileviewer.md#imgv.fit_in_view) を選択すると、元の表示に戻ります。

※ ほかのファイルを表示したときや、パネルのサイズを変更したときも、元の表示に戻ります。

![FileViewer Panel でホイールを回して画像を拡大し、ドラッグして表示位置を移動するところ](fviewer_zoom)

## パネルいっぱいに表示する {#fit .stack data-alias="全体 いっぱい 余白 黒い 隙間 切れる Toggle Fit Mode contain cover Contain/Cover フィット"}

初期設定では、画像の全体が収まるように表示されます。マウスの右ボタンを押したままクリックすると、余白が残らないように、パネルいっぱいに広げて表示されます。もう一度行うと元に戻ります。

※ 広げると、はみ出した部分は切れて表示されます。画像は、ドラッグすると切れた部分を表示できます。

※ 動画とアニメーション画像でも、同じ操作で切り替えられます。画像・動画・アニメーション画像の設定は別々です。

※ 画像は、メニューの [**Widgets › FileViewer › Toggle Fit Mode**](commands-widgets-fileviewer.md#imgv.toggle_fit_mode) でも切り替えられます。

![画像の全体を表示した FileViewer Panel（左）と、いっぱいに広げて表示した FileViewer Panel（右）](fit_mode)

## 複数の画像を並べて表示する {#spread .stack data-alias="見開き 並べる 2 枚 漫画 本 左右 Image Spread Toggle Image Spread"}

メニューの [**Widgets › FileViewer › Image Spread**](commands-widgets-fileviewer.md#imgv.image_spread) を選択すると、表示している画像とその次の画像が、本の見開きのように右から左へ並びます。

1 枚だけの表示に戻すには、[**Toggle Image Spread**](commands-widgets-fileviewer.md#imgv.toggle_image_spread) を選択します。

※ 並べる枚数（16 枚まで）と向きは、オプションで変更できます。くわしくは「[メニューの使い方](menu.md#options)」をご覧ください。

![GridViewer Panel で続けて並ぶ犬とオウムの画像を、FileViewer Panel に右から左へ並べて表示したところ](image_spread)

## スライドショーを開始する {#slideshow data-alias="スライドショー 自動 連続 再生 間隔 秒 Slideshow"}

メニューの [**Widgets › FileViewer › Slideshow**](commands-widgets-fileviewer.md#fv.toggle_slideshow) を選択すると、3 秒ごとに次のファイルが表示されます。最後のファイルまで進むと、先頭に戻って続きます。

もう一度選択すると止まります。

※ 動画は、最後まで再生してから次のファイルに進みます。

※ 表示する秒数は、オプションで変更できます。くわしくは「[メニューの使い方](menu.md#options)」をご覧ください。

※ FileViewer Panel にカーソルを合わせて Space キーを押すと、FileViewer Panel だけをウィンドウいっぱいに表示できます。くわしくは「[画面レイアウトの変更](layout.md#solo)」をご覧ください。

![メニューの Widgets › FileViewer › Slideshow を選択し、FileViewer Panel のファイルが自動で次々に切り替わるところ](fviewer_slideshow)

## 動画を操作する {#video data-alias="動画 再生 一時停止 止める 音量 消音 ミュート シークバー 操作バー 時間 video"}

動画の上でマウスを動かすと、動画の下の端に操作バーが表示されます。左から、再生／一時停止のボタン、再生する位置を変えるバー、時間、音量のボタンです。

ホイールを回すと音量が変わり、ホイールクリックで再生／一時停止を切り替えられます。

※ 動画の再生には、拡張機能 video が必要です。再生速度の変更やコマ送りなど、ほかの操作について、くわしくは「[video](extension-video.md#viewer-video)」をご覧ください。

![FileViewer Panel で動画を表示し、マウスを動かして操作バーを表示したところ](ext_video_viewer)

## マウスとキーボードの操作 {#keys data-alias="ショートカット 操作 マウス キーボード 一覧 割り当て"}

<details markdown="1">
<summary>初期設定の操作一覧</summary>

| 操作 | 動作 |
|---|---|
| 右半分をクリック<br>↓ キー | 次のファイルを表示 |
| 左半分をクリック<br>↑ キー | 前のファイルを表示 |
| ホイール | 画像：拡大・縮小<br>動画：音量を変更 |
| ドラッグ | 画像：表示位置を移動 |
| ホイールクリック | 動画：再生／一時停止 |
| 右ボタン + クリック | 全体を表示／パネルいっぱいに表示 |
| 右クリック | メニューを表示 |
| Shift + クリック | ほかのアプリで開く（初回はアプリを指定） |
| Shift + 右クリック<br>左ボタン + 右クリック | エクスプローラーで右クリックしたときのメニューを表示 |
| 右ボタン + 「進む」ボタン | GridViewer Panel を、表示しているファイルまでスクロール |
| 右ボタン + 「戻る」ボタン | Folder Tree Panel で、表示しているファイルのフォルダを選択 |
| 「進む」「戻る」ボタン<br>1 キー | [マーク](commands-selection.md#mark)を付ける／外す（初回はマークの種類を選択） |
| W キー・S キー | Folder Tree Panel で、同じ階層の前・次のフォルダを選択 |
| A キー・D キー | Folder Tree Panel で、上・下の階層のフォルダを選択 |
| Space キー | FileViewer Panel だけをウィンドウいっぱいに表示／元に戻す |
| Del キー | 表示しているファイルをごみ箱へ移動 |
| Ctrl + C キー・Ctrl + X キー | 表示しているファイルをコピー・切り取り |

※ キーは、FileViewer Panel にカーソルを合わせて押します。「進む」「戻る」ボタンは、マウスの側面にあるボタンです。

※ ZIP ファイルの中のファイルを表示しているときに Del キーやコピー・切り取りのキーを押すと、ZIP ファイルごと対象になります。

</details>

※ 操作の割り当ては変更できます。くわしくは「[操作の割り当て](bindings.md)」をご覧ください。
