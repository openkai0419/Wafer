title: GridViewerパネル
lead: FolderTreeパネルで選択したフォルダから収集したファイルを、サムネイルで並べて表示します。Searchパネルで検索・絞り込みした結果もここに表示されます。

<figure class="full">
<div class="shot"><img data-themed src="media/panels.webp" srcset="media/panels@2x.webp 2x" width="992" height="690" alt="Viewer の画面。1 Toolbarパネル、2 FolderTreeパネル、3 Searchパネル、4 GridViewerパネル、5 FileViewerパネル、6 MetaViewerパネル"></div>
<figcaption><span><i class="n">1</i><a href="panel-toolbar.md">Toolbarパネル</a></span><span><i class="n">2</i><a href="panel-folder-tree.md">FolderTreeパネル</a></span><span><i class="n">3</i><a href="panel-search.md">Searchパネル</a></span><span><i class="n">4</i><b>GridViewerパネル</b></span><span><i class="n">5</i><a href="panel-content-viewer.md">FileViewerパネル</a></span><span><i class="n">6</i><a href="panel-meta-viewer.md">MetaViewerパネル</a></span></figcaption>
</figure>

## ファイルを選択する {#select data-alias="選択 えらぶ 複数選択 範囲選択 全選択 囲む 矩形 Select All"}

ファイルをクリックすると選択できます。選択したファイルはコピーや削除など[メニュー](menu.md)の操作の対象になります。

| 操作 | 選択のしかた |
|---|---|
| クリック | そのファイルだけを選択<br>（そのファイルだけを選択しているときは選択を解除） |
| Ctrl + クリック<br>右ボタン + クリック | 選択に追加／選択を解除 |
| Shift + クリック | 最後に選択したファイルからの範囲を選択に追加 |
| Shift + ドラッグ | 囲んだファイルを選択 |
| Alt + ドラッグ | 囲んだファイルを選択に追加 |
| Ctrl + ドラッグ | 囲んだファイルの選択を解除 |
| Ctrl + A キー | すべてのファイルを選択 |

※ 選択しただけでは FileViewerパネルに表示されません。

※ キーを押さずにドラッグすると、ファイルをほかのアプリへ持ち出す操作になります。

## ファイルを表示する {#open data-alias="開く 表示 ダブルクリック 関連付け アプリで開く Open File"}

ファイルをダブルクリックすると、[FileViewerパネル](panel-content-viewer.md)に表示されます。右ボタンを押したままダブルクリックすると、Windows でその種類のファイルに関連付けたアプリで開きます。

※ FileViewerパネルでの操作について、くわしくは「[ファイルの表示](view.md)」をご覧ください。

## サムネイルサイズを変更する {#size data-alias="サイズ おおきさ 大きさを変える 拡大 縮小 ズーム zoom scale Reset Scale"}

Ctrl キーを押しながらホイールを回すと、サムネイルのサイズを変更できます。上に回すと拡大、下に回すと縮小します。1 目盛りで 1.1 倍ずつ変わります。右ボタンを押したままホイールを回しても、同じように変更できます。

メニューの **Widgets › GridViewer › Reset Scale** を選択すると、初期設定のサイズに戻ります。初期設定のサイズでは、サムネイルの高さがメインのモニターの幅の 10 分の 1 になります。

※ メニューの **Widgets › GridViewer › Keep Position** から、サイズの変更や並べ替えのあとにどのファイルを画面に残すかを選択できます。くわしくは「[GridViewerパネルのコマンド](commands-grid.md#keep-position)」をご覧ください。

![サムネイルを拡大・縮小したところ](zoom)

## レイアウトを変更する {#layout data-alias="ならべかた 並べ方 配置 向き 方向 縦 横 arrange layout orientation Cycle Orientation"}

メニューの **Widgets › GridViewer › Layout** から、レイアウトを選択できます。

<div class="picker">
<div class="opts" role="radiogroup" aria-label="レイアウト">
<label><input type="radio" name="ly" value="justified" checked><span><b>Justified</b><small>各行の高さをそろえ、端まで詰めて表示</small></span></label>
<label><input type="radio" name="ly" value="masonry"><span><b>Masonry</b><small>各列の幅をそろえて表示</small></span></label>
<label><input type="radio" name="ly" value="bento"><span><b>Bento</b><small>大小の枠を組み合わせて表示</small></span></label>
<label><input type="radio" name="ly" value="multiSpan"><span><b>MultiSpan Grid</b><small>縦横比に合わせて最大 3×3 のマスに表示</small></span></label>
<label><input type="radio" name="ly" value="multiSpanTiling"><span><b>MultiSpan Tiling</b><small>正方形と横長・縦長のマスで隙間なく表示</small></span></label>
<label><input type="radio" name="ly" value="spiral"><span><b>Spiral</b><small>黄金比のらせん状に表示</small></span></label>
</div>
<div class="stage shot">
<img data-ly="justified" class="on" src="media/layout_justified.webp" srcset="media/layout_justified@2x.webp 2x" width="650" height="540" alt="Justified">
<img data-ly="masonry" src="media/layout_masonry.webp" srcset="media/layout_masonry@2x.webp 2x" width="650" height="540" alt="Masonry">
<img data-ly="bento" src="media/layout_bento.webp" srcset="media/layout_bento@2x.webp 2x" width="650" height="540" alt="Bento">
<img data-ly="multiSpan" src="media/layout_multiSpan.webp" srcset="media/layout_multiSpan@2x.webp 2x" width="650" height="540" alt="MultiSpan Grid">
<img data-ly="multiSpanTiling" src="media/layout_multiSpanTiling.webp" srcset="media/layout_multiSpanTiling@2x.webp 2x" width="650" height="540" alt="MultiSpan Tiling">
<img data-ly="spiral" src="media/layout_spiral.webp" srcset="media/layout_spiral@2x.webp 2x" width="650" height="540" alt="Spiral">
</div>
</div>

同じメニューで、ファイルの並ぶ向きも選択できます。

<div class="picker">
<div class="opts" role="radiogroup" aria-label="並ぶ向き">
<label><input type="radio" name="ori" value="z" checked><span><b>Z (↘)</b><small>左から右へ並び、下の行へ続く</small></span></label>
<label><input type="radio" name="ori" value="s"><span><b>S (↙)</b><small>右から左へ並び、下の行へ続く</small></span></label>
<label><input type="radio" name="ori" value="n"><span><b>И (↘)</b><small>上から下へ並び、右の列へ続く</small></span></label>
<label><input type="radio" name="ori" value="rn"><span><b>N (↙)</b><small>上から下へ並び、左の列へ続く</small></span></label>
</div>
<div class="stage shot">
<img data-ly="z" class="on" src="media/orientation_z.webp" srcset="media/orientation_z@2x.webp 2x" width="650" height="540" alt="Z (↘)">
<img data-ly="s" src="media/orientation_s.webp" srcset="media/orientation_s@2x.webp 2x" width="650" height="540" alt="S (↙)">
<img data-ly="n" src="media/orientation_n.webp" srcset="media/orientation_n@2x.webp 2x" width="650" height="540" alt="И (↘)">
<img data-ly="rn" src="media/orientation_rn.webp" srcset="media/orientation_rn@2x.webp 2x" width="650" height="540" alt="N (↙)">
</div>
</div>

右ボタンを押したままホイールクリックすると、レイアウトと並ぶ向きが順に切り替わります。

※ И と N では横にスクロールします。

※ Bento・MultiSpan Grid・MultiSpan Tiling・Spiral は拡張機能 [additional_layout](extension-additional_layout.md) のレイアウトです。

※ additional_layout の Justified (Optimized) と Partition (Aspect) は初期設定で無効です。[PluginManagerパネル](panel-plugin-manager.md)の additional_layout でオンにして **Save** をクリックし、再起動すると使えます。

※ ファイルの並べ替えは Searchパネルで行います。くわしくは「[Searchパネル](panel-search.md)」をご覧ください。

## 自動でスクロールする {#autoscroll data-alias="自動スクロール スライドショー 流す オートスクロール AutoScroll"}

ホイールクリックすると、GridViewerパネルが自動でスクロールを始めます。もう一度ホイールクリックするか、ホイールを回すと止まります。loop がオフなら、最後まで進んだときも止まります。メニューの **Widgets › GridViewer › AutoScroll** を選択すると、開始／停止を切り替えられます。

※ サムネイルが初期設定のサイズより小さいときは、ゆっくりスクロールします。

※ スクロール中に同じメニューの **AutoScroll Speed Up**・**AutoScroll Speed Down** を選択すると、速さが 10 ずつ変わります。

![ホイールクリックで GridViewerパネルが自動でスクロールするところ](autoscroll)

## 自動スクロールの設定を変更する {#autoscroll-options data-alias="自動スクロール 速さ 速度 ループ 繰り返し speed loop query_on_loop AutoScroll"}

メニューの **Widgets › GridViewer › AutoScroll** から、自動スクロールの設定を変更できます。この項目の右端のボタンをクリックすると、次の設定の画面が表示されます。**Save** をクリックすると保存され、次からその設定でスクロールします。

※ 右端のボタンの使い方について、くわしくは「[メニューの使い方](menu.md#choose)」をご覧ください。

| 設定 | 内容 |
|---|---|
| speed | 速さ（初期設定は 50）<br>数値が大きいほど速い |
| loop | 最後まで進んだら先頭へ戻って続ける（初期設定はオフ） |
| query_on_loop | 先頭へ戻るたびに検索をやり直す（初期設定はオフ） |

## FileViewerパネルに合わせてスクロールする {#sync data-alias="同期 追従 連動 ついてくる 自動スクロール Sync with FileViewer"}

メニューの **Widgets › GridViewer › Sync with FileViewer** をオンにすると、FileViewerパネルでファイルを表示するたびに、そのファイルの位置まで GridViewerパネルがスクロールします。次・前のファイルを表示したときも同じです。

※ 初期設定ではオフです。

※ GridViewerパネルを操作してから 3 秒間はスクロールしません。ドラッグで囲んで選択している間と自動スクロール中も同じです。

※ メニューの **Widgets › GridViewer › Scroll Anchor** から、ファイルを合わせる位置（中央か上端か）を選択できます。くわしくは「[GridViewerパネルのコマンド](commands-grid.md#scroll-anchor)」をご覧ください。

※ FileViewerパネルの List Mode にある Sync とは別の設定です。

## 動画・アニメーション画像を再生する {#play data-alias="動画 再生 プレビュー 自動再生 音量 GIF アニメーション video animated Autoplay"}

GridViewerパネルの中でも動画とアニメーション画像を再生できます。動画はカーソルを合わせている間と、選択している間に再生されます。アニメーション画像は、表示されている間ずっと繰り返し再生されます。

メニューの **Widgets › Video** から、動画の再生のしかたを変更できます。

| 項目 | 内容 |
|---|---|
| Autoplay on Select | 選択した動画を再生（初期設定はオン） |
| Autoplay on Hover | カーソルを合わせた動画を再生（初期設定はオン） |
| Autoplay on Appear | 表示されている動画を再生（初期設定はオフ） |
| Pause in Background | ほかのアプリを操作している間は一時停止（初期設定はオフ） |
| Max Playback Slots | 選択・表示で同時に再生する動画の数（初期設定は 3） |
| Preview Volume Up<br>Preview Volume Down | 音量を 5 ずつ変更（音量の初期設定は 20） |

※ 動画は拡張機能 [video](extension-video.md)、アニメーション画像は [animated](extension-animated.md) をインストールすると再生されます。

※ メニューでは、見出しの **Video Viewer** より上の項目が GridViewerパネルでの再生、下の項目が FileViewerパネルでの再生の設定です。Pause in Background は両方にあります。

## バッジの表示を変更する {#badge data-alias="バッジ 印 しるし マーク オーバーレイ overlay badge Show overlay badges"}

ファイルにマークを付けると、サムネイルの上にバッジが表示されます。メニューの **Widgets › GridViewer › Show overlay badges** をオフにすると、バッジが表示されなくなります。

メニューの **Widgets › GridViewer › Overlay badge size** から、バッジのサイズを変更できます。この項目の右端のボタンをクリックし、size に 4〜40 の数値を入力して **Execute** をクリックすると、サイズが変わります。**Save** をクリックすると数値が保存されます。初期設定は 8 です。

※ マークの付け方について、くわしくは「[マークのコマンド](commands-mark.md)」をご覧ください。

![Widgets › GridViewer の Overlay badge size の右端のボタン](badge_menu)

## ファイルをコピー・移動する {#transfer data-alias="ドラッグ ドロップ ドラッグアンドドロップ D&D 持ち出す 取り込む コピー 移動 エクスプローラー"}

GridViewerパネルのファイルをドラッグすると、エクスプローラーなどほかのアプリへ持ち出せます。選択しているファイルはまとめて持ち出されます。コピーか移動かはドロップした先のアプリで決まります。

ほかのアプリから GridViewerパネルのファイルの上にドロップすると、そのファイルと同じフォルダにコピーされます。Shift キーを押しながらドロップすると移動します。ドラッグ中はコピー先・移動先のフォルダがサムネイルの上に表示されます。

※ 選択していないファイルをドラッグすると、そのファイルだけを選択して持ち出します。

※ 同じ名前のファイルがあるときは、どうするかを確認する画面が表示されます。

※ GridViewerパネルにファイルが無いときは、FolderTreeパネルで選択しているフォルダにコピーします。コピーする前に確認する画面が表示されます。フォルダを複数選択しているときはコピー先を選択する画面が表示されます。1 つも選択していないときは、フォルダを選択するよう求める画面が表示され、コピーされません。

※ GridViewerパネルの中でドラッグ & ドロップしても、ファイルは動きません。

## マウスとキーボードの操作 {#keys data-alias="ショートカット そうさ 標準の操作 マウス キーボード 選択 割り当て shortcut"}

操作の割り当ては変更できます。<kbd>M</kbd> キーを押すとマウスの操作の割り当て画面、<kbd>K</kbd> キーを押すとキーボードの操作の割り当て画面が表示されます。

※ くわしくは「[操作の割り当て](bindings.md)」をご覧ください。

※ コピー・削除などのキーはほかのパネルと共通です。くわしくは「[ファイルのコマンド](commands-file.md)」をご覧ください。

※ パネルの配置について、くわしくは「[画面レイアウトの変更](layout.md)」をご覧ください。

<details markdown="1">
<summary>初期設定の操作一覧</summary>

| 操作 | 動作 |
|---|---|
| クリック | ファイルを選択 |
| Ctrl + クリック<br>右ボタン + クリック | 選択に追加／選択を解除 |
| Shift + クリック | 範囲を選択に追加 |
| Shift + ドラッグ | 囲んだファイルを選択 |
| Alt + ドラッグ | 囲んだファイルを選択に追加 |
| Ctrl + ドラッグ | 囲んだファイルの選択を解除 |
| Ctrl + A キー | すべてのファイルを選択 |
| ダブルクリック | FileViewerパネルに表示 |
| 右ボタン + ダブルクリック | 関連付けたアプリで開く |
| ホイール | スクロール |
| Ctrl + ホイール<br>右ボタン + ホイール | サムネイルサイズを変更 |
| ホイールクリック | 自動スクロールを開始／停止 |
| 右ボタン + ホイールクリック | レイアウトと並ぶ向きを切り替え |
| ドラッグ | ファイルをほかのアプリへ持ち出し |
| ドロップ | ファイルをコピー |
| Shift + ドロップ | ファイルを移動 |

</details>
