title: zip
lead: ZIP ファイルの中のファイルを、展開しなくても表示できます。ほかのファイルと同じように並ぶので、ZIP ファイルにまとめて保存した画像や動画も、開いて見たり探したりできます。
alias: ZIP 書庫 アーカイブ 圧縮 解凍 展開 中身 まとめ 使いどころ

## 含まれているプラグイン {#plugins data-alias="プラグイン 種類 一覧"}

zip をインストールすると、次の 5 つのプラグインが加わります。

※ それぞれのオンとオフは、[Plugin Manager Panel](panel-plugin-manager.md) で切り替えられます。くわしくは「[プラグインを有効にする](extensions.md#manager)」をご覧ください。

| 種類 | 名前 |
|---|---|
| [CollectorPlugin](kind-collector.md) | [zip](#collector-zip) |
| [LoaderPlugin](kind-imageloader.md) | [zip](#loader-zip) |
| [GridPlugin](kind-grid.md) | [zip](#grid-zip) |
| [ViewerPlugin](kind-viewer.md) | [zip](#viewer-zip) |
| [CommandPlugin](kind-command.md) | [Widgets › Zip](#command-widgets-zip) |

## CollectorPlugin {#collector data-alias="収集 記録 一覧"}

### zip {#collector-zip data-default="オン" data-alias="中のファイル 並ぶ 検索 削除 Delete Rename パスワード entries"}

#### 概要 {#collector-zip-summary}

ZIP ファイルの中のファイルを、1 つずつ[データベース](folders.md#database)に記録できるようにします。中のファイルが、ほかのファイルと同じように [GridViewer Panel](panel-grid.md) に並び、名前やパスから検索もできるようになります。

次の画像では、左上が ZIP ファイル、その後ろが中の写真です。

![GridViewer Panel に、ZIP ファイルと、その中の写真が並んだところ](ext_zip_grid)

! 中のファイルをコピー・切り取り・名前の変更・削除・ドラッグなどをすると、ZIP ファイル全体が対象になります。たとえば、中の写真を 1 枚だけ選択して削除しても、ZIP ファイルがごみ箱へ移動します。

#### 対応拡張子 {#collector-zip-files}

.zip

#### できること {#collector-zip-actions}

- [Search Panel](panel-search.md) で、中のファイルの名前やパスからも探せます。
- メニューの [**Query › Include Contained/Virtual Files**](commands-query.md#qry.toggle_include_contained_files) をオフにすると、中のファイルが並ばなくなります。初期設定ではオンです。
- メニューの [**Query › Contained Order**](commands-query.md#contained-order) で、中のファイルを ZIP ファイルのすぐ後ろにまとめて並べられます。初期設定では、ZIP ファイルの外のファイルと混ざって、ソートの順に並びます。
- ZIP ファイルをダブルクリックすると、[MetaViewer Panel](panel-meta-viewer.md) の **zip** に、中のファイルの数が **entries** として表示されます。

※ 中のファイルのうち、パスワードが付いているものは並びません。中に別の ZIP ファイルがあるとき、その ZIP ファイルは並びますが、その中身は並びません。

※ 色・AI のタグ・撮影日時などの情報は、中のファイルごとには記録されません。サイズと更新日時は、ZIP ファイルのものになります。

※ 中のファイルにタグを付けると、ZIP ファイルと、その中のすべてのファイルに付きます。

※ データベースごとに、収集に使うかを切り替えられます。中のファイルが並ばないときは、[Plugin Manager Panel](panel-plugin-manager.md) の **Collectors** Tab で、使うデータベースの列にチェックが付いているかを確かめてください。くわしくは「[収集に使うプラグインを選ぶ](metadata.md#collectors)」をご覧ください。

## LoaderPlugin {#loader data-alias="読み込み ローダー"}

### zip {#loader-zip data-default="オン" data-alias="サムネイル WebUI"}

#### 概要 {#loader-zip-summary}

ZIP ファイルの中のファイルを取り出して、読み込めるようにします。[WebUI](webui-browse.md) で、中のファイルのサムネイルの表示や、画像の表示・動画の再生ができるようになります。

#### 対応拡張子 {#loader-zip-files}

.zip

※ [image](extension-image.md) もインストールすると、画像のサムネイルが、Windows のサムネイルではなく元の画像から作られます。

## GridPlugin {#grid data-alias="グリッド セル サムネイル"}

### zip {#grid-zip data-default="オン" data-alias="GridViewer セル サムネイル 再生"}

#### 概要 {#grid-zip-summary}

ZIP ファイルの中のファイルを、[GridViewer Panel](panel-grid.md) のセルに表示できるようにします。セルには、中のファイルの種類に合わせて、サムネイルや動画などが表示されます。

#### 対応拡張子 {#grid-zip-files}

.zip

※ 中の画像は [image](extension-image.md)、アニメーション画像は [animated](extension-animated.md)、動画は [video](extension-video.md) もインストールすると、ZIP ファイルの外にあるときと同じように表示・再生できます。

※ 動画と、HEIC・RAW など一部の画像は、ZIP ファイルの中では正方形のセルに表示され、はみ出した部分は切れて表示されます。

## ViewerPlugin {#viewer data-alias="ビューア 表示"}

### zip {#viewer-zip data-default="オン" data-alias="FileViewer 次 前 続けて"}

#### 概要 {#viewer-zip-summary}

ZIP ファイルの中のファイルを、[FileViewer Panel](panel-content-viewer.md) に表示できるようにします。画像の拡大・縮小や動画の再生など、表示中の操作は、ZIP ファイルの外にあるときと同じです。

![GridViewer Panel で ZIP ファイルの中の写真をダブルクリックして FileViewer Panel に表示し、↓ キーで次の写真に切り替えているところ](ext_zip_viewer)

#### 対応拡張子 {#viewer-zip-files}

.zip

※ 中の画像は [image](extension-image.md)、アニメーション画像は [animated](extension-animated.md)、動画は [video](extension-video.md) もインストールすると、ZIP ファイルの外にあるときと同じように表示・再生できます。

#### できること {#viewer-zip-actions}

- ZIP ファイルの外にあるときと同じように、次・前のファイルへ切り替えられます。
- メニューの [**Widgets › FileViewer › Open Contained Files as List**](commands-widgets-fileviewer.md#fv.open_contained_files_as_list) をオンにすると、GridViewer Panel に中のファイルが並んでいなくても、ZIP ファイルをダブルクリックして、中のファイルを続けて表示できます。初期設定ではオフです。

## CommandPlugin {#command data-alias="コマンド メニュー"}

### Widgets › Zip {#command-widgets-zip data-default="オン" data-alias="Widgets/Zip Cache Limit キャッシュ 容量 ディスク"}

#### 概要 {#command-widgets-zip-summary}

ZIP ファイルから取り出したファイルを、キャッシュとしてディスクに残しておく量の上限を、メニューから変更できるようにします。

#### 追加されるもの {#command-widgets-zip-adds}

[メニュー](menu.md)の [**Widgets › Zip**](commands-widgets-zip.md) から、次の項目を選択できます。

| ラベル | 項目 |
|---|---|
| Zip | [Cache Limit...](commands-widgets-zip.md#zip.cache_limit) |

#### できること {#command-widgets-zip-actions}

- [Cache Limit...](commands-widgets-zip.md#zip.cache_limit) で、キャッシュに使うディスクの量の上限を変更できます。初期設定は 5 GiB です。

※ 中のファイルを表示すると、そのファイルが ZIP ファイルから取り出され、Wafer のキャッシュのフォルダに保存されます。取り出したファイルは、上限を超えたときや、しばらく開いていないときに、自動で削除されます。元の ZIP ファイルは変わりません。
