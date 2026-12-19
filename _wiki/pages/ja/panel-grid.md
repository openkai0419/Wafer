title: GridViewerパネル
lead: FolderTreeパネルで選択したフォルダのファイルを、サムネイルで並べて表示します。

<figure class="full">
<div class="shot"><img data-themed src="media/overview.webp" srcset="media/overview@2x.webp 2x" width="992" height="690" alt="Wafer のメイン画面。1 GridViewerパネル、2 FolderTreeパネル、3 Searchパネル、4 FileViewerパネル、5 MetaViewerパネル"></div>
<figcaption><span><i class="n">1</i><b>GridViewerパネル</b></span><span><i class="n">2</i><a href="panel-folder-tree.md">FolderTreeパネル</a></span><span><i class="n">3</i><a href="panel-search.md">Searchパネル</a></span><span><i class="n">4</i><a href="panel-content-viewer.md">FileViewerパネル</a></span><span><i class="n">5</i><a href="panel-meta-viewer.md">MetaViewerパネル</a></span></figcaption>
</figure>

## サムネイルサイズを変更する {#size data-alias="サイズ おおきさ 大きさを変える 拡大 縮小 ズーム zoom scale"}

<kbd>Ctrl</kbd> キーを押しながらマウスホイールを回すと、サムネイルのサイズを変更できます。上に回すと拡大、下に回すと縮小します。

![サムネイルを拡大・縮小したところ](zoom)

## レイアウトを変更する {#layout data-alias="ならべかた 並べ方 配置 arrange layout"}

[メニュー](menu.md)の **Widgets › GridViewer › Layout** から、レイアウトを選択できます。

<div class="picker">
<div class="opts" role="radiogroup" aria-label="レイアウト">
<label><input type="radio" name="ly" value="justified" checked><span><b>Justified</b><small>各行の高さをそろえ、端まで詰めて表示</small></span></label>
<label><input type="radio" name="ly" value="masonry"><span><b>Masonry</b><small>各列の幅をそろえて表示</small></span></label>
<label><input type="radio" name="ly" value="multiSpan"><span><b>MultiSpan Grid</b><small>縦横比に合わせたサイズのマスに表示</small></span></label>
<label><input type="radio" name="ly" value="bento"><span><b>Bento</b><small>大小の枠を組み合わせて表示</small></span></label>
<label><input type="radio" name="ly" value="spiral"><span><b>Spiral</b><small>黄金比のらせん状に表示</small></span></label>
</div>
<div class="stage shot">
<img data-ly="justified" class="on" src="media/layout_justified.webp" srcset="media/layout_justified@2x.webp 2x" width="650" height="540" alt="Justified">
<img data-ly="masonry" src="media/layout_masonry.webp" srcset="media/layout_masonry@2x.webp 2x" width="650" height="540" alt="Masonry">
<img data-ly="multiSpan" src="media/layout_multiSpan.webp" srcset="media/layout_multiSpan@2x.webp 2x" width="650" height="540" alt="MultiSpan Grid">
<img data-ly="bento" src="media/layout_bento.webp" srcset="media/layout_bento@2x.webp 2x" width="650" height="540" alt="Bento">
<img data-ly="spiral" src="media/layout_spiral.webp" srcset="media/layout_spiral@2x.webp 2x" width="650" height="540" alt="Spiral">
</div>
</div>

※ MultiSpan Grid・MultiSpan Tiling・Bento・Spiral は、拡張機能 [additional_layout](extension-additional_layout.md) のレイアウトです。

## ファイルを並べ替える {#sort data-alias="ソート ならびじゅん 並び順 順番 並べ替え 並び替え 昇順 降順 sort"}

Searchパネルの並べ替えボタンをクリックすると、名前、更新日時、サイズなどの順に並べ替えられます。

![Searchパネルの並べ替えボタン](sort)

## 表示位置の基準を変更する {#keep data-alias="スクロール位置 いち ずれる 表示位置を保つ keep position"}

サムネイルサイズの変更や並べ替えのあと、どのファイルを画面の中央に残すかを選択できます。

メニューの **Widgets › GridViewer › Keep Position** から、次の 3 つを選択できます。

| Keep Position | 画面の中央に残るもの |
|---|---|
| Center Item (Index)（初期設定） | 中央にあった順番の位置<br>並べ替えると、別のファイルになることがある |
| Center Item (Path) | 中央にあったファイル |
| Selection | 選択中のファイル |

## パネルを移動する {#place data-alias="場所 置き場所 移動 配置 パネル ドッキング Edit Mode move"}

メニューの **Panel › Edit Mode** をオンにすると、パネルをドラッグして移動できます。

※ くわしくは「[画面レイアウトの変更](layout.md)」をご覧ください。

## マウスとキーボードの操作 {#keys data-alias="ショートカット そうさ 標準の操作 マウス キーボード 選択 割り当て shortcut"}

操作の割り当ては変更できます。<kbd>M</kbd> キーを押すとマウス、<kbd>K</kbd> キーを押すとキーボードの、操作の割り当て画面が表示されます。

※ くわしくは「[操作の割り当て](bindings.md)」をご覧ください。

<details markdown="1">
<summary>初期設定の操作一覧</summary>

| 操作 | 動作 |
|---|---|
| クリック | ファイルを選択 |
| Ctrl + クリック | 選択に追加／選択を解除 |
| Shift + クリック | 範囲を選択 |
| Shift + ドラッグ | 囲んだファイルを選択 |
| Alt + ドラッグ | 囲んだファイルを選択に追加 |
| Ctrl + ドラッグ | 囲んだファイルの選択を解除 |
| ダブルクリック | FileViewerパネルに表示 |
| ホイールクリック | 自動スクロールを開始／停止 |
| Space | GridViewerパネルだけをウィンドウいっぱいに表示<br>もう一度押すと元に戻る |

</details>
