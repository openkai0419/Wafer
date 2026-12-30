title: GridViewer Panel
lead: Folder Tree Panel で選択したフォルダのファイルを、サムネイルで並べて表示します。Search Panel で検索・絞り込みした結果もここに表示されます。

<figure class="full">
<div class="shot"><img data-themed src="media/panels.webp" srcset="media/panels@2x.webp 2x" width="992" height="690" alt="Viewer の画面。1 Toolbar Panel、2 Folder Tree Panel、3 Search Panel、4 GridViewer Panel、5 FileViewer Panel、6 MetaViewer Panel"></div>
<figcaption><span><i class="n">1</i><a href="panel-toolbar.md">Toolbar Panel</a></span><span><i class="n">2</i><a href="panel-folder-tree.md">Folder Tree Panel</a></span><span><i class="n">3</i><a href="panel-search.md">Search Panel</a></span><span><i class="n">4</i><b>GridViewer Panel</b></span><span><i class="n">5</i><a href="panel-content-viewer.md">FileViewer Panel</a></span><span><i class="n">6</i><a href="panel-meta-viewer.md">MetaViewer Panel</a></span></figcaption>
</figure>

## ファイルを選択する {#select data-alias="選択 えらぶ 複数選択 範囲選択 全選択 囲む 矩形 Select All"}

ファイルをクリックすると選択できます。選択したファイルはコピーや削除など[メニュー](menu.md)の操作の対象になります。

| 操作 | 選択のしかた |
|---|---|
| クリック | そのファイルだけを選択<br>（そのファイルだけを選択しているときは選択を解除） |
| Ctrl + クリック<br>右ボタン + クリック | 選択に追加／選択を解除 |
| Shift + クリック | 最後に選択したファイルからの範囲を選択に追加 |
| Ctrl + A キー | すべてのファイルを選択 |

※ 選択しただけでは FileViewer Panel に表示されません。

※ Shift キーなどを押しながらドラッグすると、囲んだファイルを選択できます。くわしくは「[メニューにないコマンド](commands-no-menu.md#gridviewer)」をご覧ください。

## ファイルを表示する {#open data-alias="開く 表示 ダブルクリック 関連付け アプリで開く Open File"}

ファイルをダブルクリックすると、[FileViewer Panel](panel-content-viewer.md) に表示されます。右ボタンを押したままダブルクリックすると、Windows でその種類のファイルに関連付けたアプリで開きます。

※ FileViewer Panel での操作について、くわしくは「[FileViewer Panel](panel-content-viewer.md)」をご覧ください。

## サムネイルサイズを変更する {#size data-alias="サイズ おおきさ 大きさを変える 拡大 縮小 ズーム zoom scale Reset Scale"}

Ctrl キーを押しながらホイールを回すと、サムネイルのサイズを変更できます。上に回すと拡大、下に回すと縮小します。1 目盛りで 1.1 倍ずつ変わります。右ボタンを押したままホイールを回しても、同じように変更できます。

サムネイルサイズは、Justified では行の高さ、Masonry では列の幅の目安です。GridViewer Panel の幅に合わせて変わり、パネルの幅を変えても 1 行に並ぶ数はおおよそ同じです。メニューの **Widgets › GridViewer › Reset Scale** を選択すると、初期設定のサイズに戻ります。

※ **Reset Scale** について、くわしくは「[Widgets › GridViewer Commands](commands-widgets-gridviewer.md#grid.scale_reset)」をご覧ください。

※ メニューの **Widgets › GridViewer › Keep Position** から、サイズの変更やソートのあとにどのファイルを画面に残すかを選択できます。くわしくは「[Widgets › GridViewer Commands](commands-widgets-gridviewer.md#keep-position)」をご覧ください。

![サムネイルを拡大・縮小したところ](zoom)

## レイアウトを変更する {#layout data-alias="ならべかた 並べ方 配置 向き 方向 縦 横 arrange layout orientation Cycle Orientation"}

メニューの **Widgets › GridViewer › Layout** から、レイアウトを選択できます。

<div class="picker">
<div class="opts" role="radiogroup" aria-label="レイアウト">
<label><input type="radio" name="ly" value="justified" checked><span><b>Justified</b><small>各行の高さをそろえ、端まで詰めて表示</small></span></label>
<label><input type="radio" name="ly" value="masonry"><span><b>Masonry</b><small>各列の幅をそろえて表示</small></span></label>
<label><input type="radio" name="ly" value="bento"><span><b>Bento</b><small>大小の枠を組み合わせて表示</small></span></label>
<label><input type="radio" name="ly" value="multiSpan"><span><b>MultiSpan Grid</b><small>縦横比と空いている場所に合わせて最大 3×3 のマスに表示</small></span></label>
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

※ **Layout** について、くわしくは「[Widgets › GridViewer Commands](commands-widgets-gridviewer.md#layout)」をご覧ください。

※ 切り替わる順について、くわしくは「[Widgets › GridViewer Commands](commands-widgets-gridviewer.md#grid.cycle_orientation)」をご覧ください。

※ И と N では横にスクロールします。

※ Bento・MultiSpan Grid・MultiSpan Tiling・Spiral は拡張機能 [additional_layout](extension-additional_layout.md) のレイアウトです。

※ additional_layout のレイアウトのうち、Justified (Optimized)・Partition (Aspect) は初期設定では使えません。[Plugin Manager Panel](panel-plugin-manager.md) で Justified (Optimized) Plugin・Partition (Aspect) Plugin をオンにして **Save** をクリックし、表示された画面で **Restart** をクリックすると使えます。

※ ファイルのソートは Search Panel で行います。くわしくは「[Search Panel](panel-search.md)」をご覧ください。

## 自動でスクロールする {#autoscroll data-alias="自動スクロール スライドショー 流す オートスクロール 速さ 速度 ループ 繰り返し speed loop query_on_loop AutoScroll"}

ホイールクリックすると、GridViewer Panel が自動でスクロールを始めます。もう一度ホイールクリックするか、ホイールを回すと止まります。メニューの **Widgets › GridViewer › AutoScroll** を選択すると、開始／停止を切り替えられます。

※ 速さや、最後まで進んだら先頭へ戻るオプションについて、くわしくは「[Widgets › GridViewer Commands](commands-widgets-gridviewer.md#grid.toggle_autoscroll)」をご覧ください。

※ スクロール中の速さは、同じメニューの **AutoScroll Speed Up**・**AutoScroll Speed Down** で変更できます。くわしくは「[Widgets › GridViewer Commands](commands-widgets-gridviewer.md#grid.autoscroll_speed_up)」をご覧ください。

![ホイールクリックで GridViewer Panel が自動でスクロールするところ](autoscroll)

## FileViewer Panel に合わせてスクロールする {#sync data-alias="同期 追従 連動 ついてくる 自動スクロール Sync with FileViewer"}

メニューの **Widgets › GridViewer › Sync with FileViewer** をオンにすると、FileViewer Panel でファイルを表示するたびに、そのファイルの位置まで GridViewer Panel がスクロールします。次・前のファイルを表示したときも同じです。

※ 初期設定ではオフです。

※ **Sync with FileViewer** について、くわしくは「[Widgets › GridViewer Commands](commands-widgets-gridviewer.md#grid.sync_file_viewer)」をご覧ください。

※ GridViewer Panel を操作してから 3 秒間はスクロールしません。ドラッグで囲んで選択している間と自動スクロール中も同じです。

※ メニューの **Widgets › GridViewer › Scroll Anchor** から、ファイルを合わせる位置（中央か上端か）を選択できます。くわしくは「[Widgets › GridViewer Commands](commands-widgets-gridviewer.md#scroll-anchor)」をご覧ください。

※ FileViewer Panel の **List Mode** にある **Sync** とは別の設定です。

![↓ キーで次のファイルを表示すると、GridViewer Panel がそのファイルまでスクロールするところ](sync)

## 動画・アニメーション画像を再生する {#play data-alias="動画 再生 プレビュー 自動再生 音量 GIF アニメーション video animated Autoplay"}

GridViewer Panel の中でも動画とアニメーション画像を再生できます。動画はカーソルを合わせている間と、選択している間に再生されます。アニメーション画像は、表示されている間ずっと繰り返し再生されます。

※ 動画は拡張機能 [video](extension-video.md#grid-video)、アニメーション画像は [animated](extension-animated.md) をインストールすると再生されます。

※ メニューの **Widgets › Video** から、動画を再生するタイミングや同時に再生する数、音量を変更できます。くわしくは「[Widgets › Video Commands](commands-widgets-video.md)」をご覧ください。

![GridViewer Panel で、動画のセルを順に選択し、同時に再生しているところ](ext_video_grid)

## バッジの表示を変更する {#badge data-alias="バッジ 印 しるし マーク オーバーレイ overlay badge Show overlay badges"}

ファイルにマークを付けると、サムネイルの上にバッジが表示されます。メニューの **Widgets › GridViewer › Show overlay badges** をオフにすると、バッジが表示されなくなります。

メニューの **Widgets › GridViewer › Overlay badge size** のオプションで、バッジのサイズを変更できます。

※ **Show overlay badges** について、くわしくは「[Widgets › GridViewer Commands](commands-widgets-gridviewer.md#grid.toggle_overlay)」をご覧ください。

※ **Overlay badge size** のオプションについて、くわしくは「[Widgets › GridViewer Commands](commands-widgets-gridviewer.md#grid.set_overlay_size)」をご覧ください。

※ マークの付け方について、くわしくは「[Selection Commands](commands-selection.md#mark)」をご覧ください。

## ファイルをコピー・移動する {#transfer data-alias="ドラッグ ドロップ ドラッグアンドドロップ D&D 持ち出す 取り込む コピー 移動 エクスプローラー"}

GridViewer Panel のファイルをドラッグしてエクスプローラーなどほかのアプリへ持ち出したり、ほかのアプリからドロップしてコピー・移動したりできます。

※ コピー先・移動先の決まり方や、同じ名前のファイルがあるときの扱いについて、くわしくは「[メニューにないコマンド](commands-no-menu.md#gridviewer)」をご覧ください。

## マウスとキーボードの操作 {#keys data-alias="ショートカット そうさ 標準の操作 マウス キーボード 選択 割り当て shortcut"}

操作の割り当ては変更できます。<kbd>M</kbd> キーを押すと **Mouse Bindings** の画面、<kbd>K</kbd> キーを押すと **Key Bindings** の画面が表示されます。

※ くわしくは「[操作の割り当て](bindings.md)」をご覧ください。

※ コピー・削除などのキーはほかのパネルと共通です。ZIP ファイルの中のファイルを選択しているときは、ZIP ファイルごと対象になります。くわしくは「[File Commands](commands-file.md)」をご覧ください。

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
| ダブルクリック | FileViewer Panel に表示 |
| 右ボタン + ダブルクリック | 関連付けたアプリで開く |
| ホイール | スクロール |
| Ctrl + ホイール<br>右ボタン + ホイール | サムネイルサイズを変更 |
| ホイールクリック | 自動スクロールを開始／停止 |
| 右ボタン + ホイールクリック | レイアウトと並ぶ向きを切り替え |
| W キー・S キー | Folder Tree Panel で、同じ階層の前・次のフォルダを選択 |
| A キー・D キー | Folder Tree Panel で、上・下の階層のフォルダを選択 |
| ドラッグ | ファイルをほかのアプリへ持ち出し |
| ドロップ | ファイルをコピー |
| Shift + ドロップ | ファイルを移動 |

</details>
