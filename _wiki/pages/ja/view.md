title: 画像・動画の表示
lead: GridViewerパネルに並んでいるファイルを、FileViewerパネルで表示します。

## ファイルを表示する {#show data-alias="開く 表示 ダブルクリック 情報 プレビュー GridViewer FileViewer MetaViewer"}

[GridViewerパネル](panel-grid.md)のファイル（1）をダブルクリックすると、FileViewerパネル（2）に表示されます。

そのファイルの情報は、MetaViewerパネル（3）に表示されます。

※ 1 回クリックすると、ファイルが選択されます。FileViewerパネルには表示されません。

※ 表示される情報について、くわしくは「[MetaViewerパネル](panel-meta-viewer.md)」をご覧ください。

※ 表示できるファイルの種類は、インストールした拡張機能で決まります。くわしくは「[拡張機能のインストール](extensions.md)」をご覧ください。

![GridViewerパネルでダブルクリックしたファイルが FileViewerパネルに表示され、その情報が MetaViewerパネルに表示されたところ](view_flow)

## 次・前のファイルを表示する {#next data-alias="前後 次 前 送る 戻る 矢印 キー クリック 切り替え"}

初期設定では、GridViewerパネルに並んでいる順に、FileViewerパネルで次・前のファイルを表示できます。

FileViewerパネルにカーソルを合わせて ↓ キーを押すと次のファイル、↑ キーを押すと前のファイルを表示します。

FileViewerパネルの右半分をクリックすると次のファイル、左半分をクリックすると前のファイルを表示します。

![FileViewerパネルの右半分と左半分をクリックして、GridViewerパネルに並んでいる順にファイルを切り替えたところ](next)

## 次・前に表示するファイルのリストを変える {#order data-alias="範囲 順番 リスト List Mode Sync Fixed Directory フォルダ"}

次・前に表示するファイルのリストを変更できます。

メニューの **Widgets › FileViewer › List Mode** から、次の 3 つを選択できます。

| List Mode | 次・前に表示するファイルのリスト |
|---|---|
| Sync（初期設定） | GridViewerパネルに並んでいるファイル<br>検索・絞り込みの条件を変えると、リストも変わる |
| Fixed | GridViewerパネルでダブルクリックしたときに並んでいたファイル |
| Directory | FileViewerパネルのファイルと同じフォルダのファイル<br>検索・絞り込みの条件は関係しない<br>中のフォルダのファイルは含まない |

※ たとえば Fixed にすると、[Searchパネル](panel-search.md)で検索・絞り込みの条件を変えても、リストは変わりません。

## GridViewerパネルを自動でスクロールする {#follow data-alias="追従 合わせる スクロール 同期 Sync with FileViewer"}

次・前のファイルを表示したとき、GridViewerパネルをそのファイルの位置まで自動でスクロールできます。

メニューの **Widgets › GridViewer › Sync with FileViewer** をオンにすると、自動でスクロールするようになります。

※ 初期設定ではオフです。List Mode の **Sync** とは別の設定です。

## FileViewerパネルで操作する {#controls data-alias="拡大 縮小 ズーム 移動 動画 再生 停止 音量 スライドショー 大きく Space"}

FileViewerパネルにカーソルを合わせて、次の操作ができます。

| 操作 | 動作 |
|---|---|
| ホイールを回す | 画像を拡大・縮小<br>動画では音量を調整 |
| ドラッグ | 拡大した画像の表示位置を移動 |
| ホイールクリック | 動画を再生／一時停止 |
| Space キー | FileViewerパネルだけをウィンドウいっぱいに表示<br>もう一度押すと元に戻る |
| メニューの **Widgets › FileViewer › Slideshow** を選択 | スライドショーを開始<br>もう一度選択すると止まる |

※ キーの操作は、カーソルのあるパネルに効きます。

※ アニメーション画像（GIF・WebP・APNG）では、拡大・移動・一時停止はできません。

※ くわしくは「[FileViewerパネル](panel-content-viewer.md)」をご覧ください。
