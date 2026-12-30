title: Viewer との違い
lead: WebUI は Viewer と同じデータベースを読み、ファイルを表示・検索します。ファイルやデータベースの変更は、Viewer で行います。

## Viewer と WebUI でできること {#compare data-alias="違い 比較 できること できないこと 機能 Viewer WebUI"}

○ はできること、― はできないことです。

| 機能 | Viewer | WebUI |
|---|---|---|
| フォルダの追加・データベースの管理 | ○（[フォルダの追加](folders.md)） | ― |
| ファイルの表示 | ○（[ファイルの表示](view.md)） | ○（[ファイルの表示・検索](webui-browse.md#show)） |
| 動画のファイルの再生 | 拡張機能 [video](extension-video.md) が再生できる形式 | MP4・WebM・M4V・OGV |
| アニメーション画像 | ○（[ファイルの表示](view.md#types)） | ○ |
| ZIP ファイルなどの中のファイル | ○（[検索・絞り込み](search.md#settings)） | ○（[WebUI のメニュー](webui-menu.md#list)） |
| スライドショー・自動スクロール | ○（[ファイルの表示](view.md#controls)・[GridViewer Panel](panel-grid.md#autoscroll)） | ○（[ファイルの表示・検索](webui-browse.md#slideshow)・[WebUI のメニュー](webui-menu.md#list)） |
| サムネイルのレイアウト | Justified・Masonry・Bento など（[GridViewer Panel](panel-grid.md#layout)） | justified・masonry（[WebUI のメニュー](webui-menu.md#list)） |
| フォルダでの絞り込み | 複数のフォルダ（[検索・絞り込み](search.md#folder)） | 1 つのフォルダ（[ファイルの表示・検索](webui-browse.md#folder)） |
| 文字での検索 | 初期設定では、**path**（フォルダ名とファイル名）から探す。英字の大文字と小文字を区別する（[検索・絞り込み](search.md#text)） | 初期設定では、すべての情報から探す。英字の大文字と小文字は区別しない（[ファイルの表示・検索](webui-browse.md#text)） |
| 条件の組み合わせ・保存 | ○（[検索・絞り込み](search.md#combine)） | ― |
| ソート | ○（[検索・絞り込み](search.md#sort)） | ○（[ファイルの表示・検索](webui-browse.md#sort)） |
| 追加したファイルの反映 | 自動で検索し直せる（[検索・絞り込み](search.md#settings)） | 再読み込みで加わる |
| 収集した情報の表示 | ○（[ファイル情報の収集](metadata.md#view)） | ○（[ファイルの表示・検索](webui-browse.md#info)） |
| タグ・メタデータの追加・変更 | ○（[ファイル情報の収集](metadata.md#add)） | ― |
| 画面レイアウト・操作の割り当ての変更 | ○（[画面レイアウトの変更](layout.md)・[操作の割り当て](bindings.md)） | ― |
| ファイルの移動・名前の変更・削除 | ○（[File Commands](commands-file.md)） | ― |
| スマートフォン・ほかの機器からの表示 | ― | ○（[ほかの機器からの表示](webui-mobile.md)） |

※ 文字での検索で語を「,」で区切ると、初期設定では、Viewer はすべての語を含むファイル、WebUI はどれかの語を含むファイルを表示します。

## WebUI で使われるプラグイン {#plugins data-alias="プラグイン 拡張機能 LoaderPlugin SortPlugin CollectorPlugin ParserPlugin"}

WebUI では、ファイルを読み込む [LoaderPlugin](kind-imageloader.md) と、ソートの基準を加える [SortPlugin](kind-sort.md) が使われます。[CollectorPlugin](kind-collector.md)・[ParserPlugin](kind-parser.md) が集めた情報も、WebUI で表示・検索できます。
