title: ファイルの表示
lead: バックグラウンドで収集したファイルは、Viewer でサムネイル・内容・ファイルの情報を表示できます。

## Viewer の画面 {#panels .stack data-alias="パネル 画面 部分 名前 Toolbar FolderTree Search GridViewer FileViewer MetaViewer"}

Viewer の画面はいくつかのパネルでできています。パネルごとに表示する内容や操作が違います。初期設定では次の 6 つのパネルが表示されます。

※ パネルの配置は変更できます。くわしくは「[画面レイアウトの変更](layout.md)」をご覧ください。

<figure><div class="shot"><img data-themed src="media/panels.webp" srcset="media/panels@2x.webp 2x" width="992" height="690" loading="lazy" alt="Viewer の画面。1 Toolbarパネル、2 FolderTreeパネル、3 Searchパネル、4 GridViewerパネル、5 FileViewerパネル、6 MetaViewerパネル"></div>
<figcaption><span><i class="n">1</i><a href="panel-toolbar.md">Toolbarパネル</a></span><span><i class="n">2</i><a href="panel-folder-tree.md">FolderTreeパネル</a></span><span><i class="n">3</i><a href="panel-search.md">Searchパネル</a></span><span><i class="n">4</i><a href="panel-grid.md">GridViewerパネル</a></span><span><i class="n">5</i><a href="panel-content-viewer.md">FileViewerパネル</a></span><span><i class="n">6</i><a href="panel-meta-viewer.md">MetaViewerパネル</a></span></figcaption></figure>

## ファイルを表示する {#show data-alias="開く 表示 ダブルクリック 情報 プレビュー GridViewer FileViewer MetaViewer"}

[GridViewerパネル](panel-grid.md)のファイル（1）をダブルクリックすると、FileViewerパネル（2）に表示されます。そのファイルの情報は MetaViewerパネル（3）に表示されます。

※ 1 回クリックするとファイルが選択されます。FileViewerパネルには表示されません。

※ 表示される情報について、くわしくは「[MetaViewerパネル](panel-meta-viewer.md)」をご覧ください。

![GridViewerパネルでダブルクリックしたファイルが FileViewerパネルに表示され、その情報が MetaViewerパネルに表示されたところ](view_flow)

## 次・前のファイルを表示する {#next data-alias="前後 次 前 送る 戻る 矢印 キー クリック 切り替え"}

初期設定では GridViewerパネルに並んでいる順に FileViewerパネルで次・前のファイルを表示できます。FileViewerパネルにカーソルを合わせて ↓ キーを押すと次のファイル、↑ キーを押すと前のファイルを表示します。FileViewerパネルの右半分をクリックすると次のファイル、左半分をクリックすると前のファイルを表示します。

![FileViewerパネルの右半分と左半分をクリックして次・前のファイルを表示したところ](next)

## ファイルの種類ごとの表示 {#types data-alias="種類 形式 拡張子 対応 画像 動画 アニメーション GIF APNG 再生 音量 シークバー 拡大 縮小 ズーム image video animated"}

FileViewerパネルはファイルの種類に合わせた拡張機能で表示します。種類ごとにできる操作が違います。

| 種類 | 表示する拡張機能 | できる操作 |
|---|---|---|
| 画像<br>（JPEG・PNG・BMP・WebP・静止画の GIF） | [image](extension-image.md) | ホイールで拡大・縮小<br>ドラッグで表示位置を移動 |
| 動画<br>（MP4・MKV・WebM・AVI・MOV など） | [video](extension-video.md) | 開くと自動で再生<br>ホイールで音量を調整<br>ホイールクリックで再生／一時停止<br>マウスを動かすと再生ボタン・シークバー・音量ボタンを表示 |
| アニメーション画像<br>（動く GIF・WebP、拡張子が .apng の APNG） | [animated](extension-animated.md) | 開くと自動で繰り返し再生<br>拡大・移動・一時停止はできない |

※ 拡張機能の image をインストールしていないと、画像はサムネイル用の小さいもので表示されます。video をインストールしていないと、動画は再生できません。くわしくは「[拡張機能のインストール](extensions.md)」をご覧ください。

![FileViewerパネルで ↓ キーを押して、画像・動画・アニメーション画像を順に表示したところ](types)

## FileViewerパネルで操作する {#controls data-alias="スライドショー 大きく 全画面 最大化 Space"}

FileViewerパネルでは次の操作ができます。

| 操作 | 動作 |
|---|---|
| Space キー | FileViewerパネルだけをウィンドウいっぱいに表示<br>もう一度押すと元に戻る |
| [メニュー](menu.md)の **Widgets › FileViewer › Slideshow** を選択 | スライドショーを開始<br>もう一度選択すると止まる |

※ キーの操作はカーソルのあるパネルに効きます。

※ くわしくは「[FileViewerパネル](panel-content-viewer.md)」をご覧ください。
