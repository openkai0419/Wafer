title: 種類の一覧
lead: プラグインは、バックグラウンドの収集で使われるもの、どのプログラムでも使われるもの、Viewer を拡張するものの 3 つのグループに分かれます。Viewer を拡張するものは、増やすものでさらに 6 つに分かれます。
alias: プラグイン 種類 グループ 分類

## 種類とグループ {#groups data-alias="収集 Indexer 読み込み WebUI Viewer 表示 サムネイル クエリ 操作 パネル"}

| グループ | Viewer での分け方 | 種類 | インストールすると |
|---|---|---|---|
| バックグラウンドの収集で使われるもの | | [CollectorPlugin](kind-collector.md) | ファイルから集めて記録する情報が増える |
| | | [ParserPlugin](kind-parser.md) | 集めた情報から作る情報が増える |
| どのプログラムでも使われるもの | | [LoaderPlugin](kind-imageloader.md) | 画像として読み込めるファイルが増える。収集、Viewer と WebUI のサムネイル・画像の読み込みに使われる |
| Viewer を拡張するもの | 表示できる形式を増やすもの | [GridPlugin](kind-grid.md) | [GridViewerパネル](panel-grid.md)のセルの中で再生できるファイルが増える |
| | | [ViewerPlugin](kind-viewer.md) | [FileViewerパネル](panel-content-viewer.md)で表示できるファイルが増える |
| | サムネイルの表示を変えるもの | [OverlayPlugin](kind-grid_overlay.md) | GridViewerパネルのセルに重ねるバッジが増える |
| | | [LayoutPlugin](kind-layout.md) | GridViewerパネルのレイアウトが増える |
| | クエリを増やすもの | [FilterPlugin](kind-filter.md) | [Searchパネル](panel-search.md)と Query メニューの絞り込みの条件が増える |
| | | [SortPlugin](kind-sort.md) | 並べ替えのしかたが増える。WebUI の並べ替えの一覧にも出る |
| | 操作を増やすもの | [CommandPlugin](kind-command.md) | [メニュー](menu.md)のコマンドが増える |
| | 特定のパネルに機能を足すもの | [DataPlugin](kind-key_value_panel.md) | [MetaViewerパネル](panel-meta-viewer.md)の専用のカードが増える |
| | | [RenamePlugin](kind-rename_source.md) | [Batch Renamerパネル](panel-batch-renamer.md)の名前を組み立てる部品が増える |
| | 独自のパネルを足すもの | [PanelPlugin](kind-panel.md) | パネルが増える |

※ 収集・Viewer・WebUI は「[Wafer の構成](structure.md)」をご覧ください。
