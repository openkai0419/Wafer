title: 種類の一覧
lead: プラグインは、使われる場所と増やすもので 8 つのグループに分かれます。
alias: プラグイン 種類 グループ 分類

## 種類とグループ {#groups data-alias="収集 Indexer 読み込み WebUI Viewer 表示 サムネイル クエリ 操作 パネル"}

| グループ | 種類 | 増えるもの・変わること |
|---|---|---|
| バックグラウンドの収集で使われるもの | [CollectorPlugin](kind-collector.md) | ファイルから集めて記録する情報が増える |
| | [ParserPlugin](kind-parser.md) | 集めた情報から作る情報が増える |
| どのプログラムでも使われるもの | [LoaderPlugin](kind-imageloader.md) | 画像として読み込めるファイルが増える。Indexer の収集と、Viewer のサムネイル・画像、WebUI のサムネイルの読み込みに使われる |
| Viewer で表示できる形式を増やすもの | [GridPlugin](kind-grid.md) | [GridViewer Panel](panel-grid.md) のセルに表示・再生できるファイルが増える |
| | [ViewerPlugin](kind-viewer.md) | [FileViewer Panel](panel-content-viewer.md) で表示できるファイルが増える |
| Viewer のサムネイルの表示を変えるもの | [OverlayPlugin](kind-grid_overlay.md) | GridViewer Panel のセルに重ねて描くバッジなどの表示が増える |
| | [LayoutPlugin](kind-layout.md) | GridViewer Panel のレイアウトが増える |
| Viewer のクエリを増やすもの | [FilterPlugin](kind-filter.md) | [Search Panel](panel-search.md) の絞り込みの条件が増える |
| | [SortPlugin](kind-sort.md) | [Search Panel](panel-search.md) と [Query Menu](commands-query.md) のソートのしかたが増える。WebUI のソートの一覧にも出る |
| Viewer の操作を増やすもの | [CommandPlugin](kind-command.md) | [メニュー](menu.md)のコマンドが増える |
| Viewer の特定のパネルに機能を足すもの | [DataPlugin](kind-key_value_panel.md) | [MetaViewer Panel](panel-meta-viewer.md) の情報のまとまりが、専用の見た目で表示される |
| | [RenamePlugin](kind-rename_source.md) | [Batch Renamer Panel](panel-batch-renamer.md) の名前を組み立てる部品が増える |
| Viewer に独自のパネルを足すもの | [PanelPlugin](kind-panel.md) | パネルが増える |

※ Indexer・Viewer・WebUI について、くわしくは「[Wafer の構成](structure.md)」をご覧ください。
