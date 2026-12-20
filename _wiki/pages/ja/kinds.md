title: 種類の一覧
lead: プラグインは、ファイルの収集で働くもの、ファイルの読み込みに使うもの、画面の部品など、働く場所で 8 つのグループに分かれます。
alias: プラグイン 種類 グループ 分類

## 種類とグループ {#groups data-alias="Indexer 読み込み パネル クエリ コマンド Batch Renamer"}

| グループ | 種類 | インストールすると |
|---|---|---|
| Indexer で動くもの | [CollectorPlugin](kind-collector.md) | ファイルから集めて記録する情報が増える |
| | [ParserPlugin](kind-parser.md) | 集めた情報から作る情報が増える |
| ファイルを読み込むときに使われるもの | [LoaderPlugin](kind-imageloader.md) | 画像として読み込めるファイルが増える |
| 標準パネルに乗る画面の部品 | [GridPlugin](kind-grid.md) | [GridViewerパネル](panel-grid.md)のセルの中で再生できるファイルが増える |
| | [ViewerPlugin](kind-viewer.md) | [FileViewerパネル](panel-content-viewer.md)で表示できるファイルが増える |
| | [DataPlugin](kind-key_value_panel.md) | [MetaViewerパネル](panel-meta-viewer.md)の専用のカードが増える |
| 独自のパネル | [PanelPlugin](kind-panel.md) | パネルが増える |
| GridViewerパネルの上に乗るもの | [OverlayPlugin](kind-grid_overlay.md) | セルに重ねるバッジが増える |
| | [LayoutPlugin](kind-layout.md) | GridViewerパネルのレイアウトが増える |
| クエリに使うもの | [FilterPlugin](kind-filter.md) | 絞り込みの条件が増える |
| | [SortPlugin](kind-sort.md) | 並べ替えのしかたが増える |
| コマンド | [CommandPlugin](kind-command.md) | [メニュー](menu.md)のコマンドが増える |
| Batch Renamerパネルで使うもの | [RenamePlugin](kind-rename_source.md) | 名前を組み立てる部品が増える |

※ 標準パネルは、[Panel メニュー](menu.md)の Core のラベルの下にあるパネルです。

## 働く場所 {#where data-alias="Indexer Viewer WebUI プログラム 場所 パネル"}

[Indexer・Viewer・WebUI](structure.md) のどこで、どの種類が働くかです。

| プログラム | 場所 | 種類 |
|---|---|---|
| Indexer | 収集 | CollectorPlugin・ParserPlugin |
| | 収集する画像の読み込み | LoaderPlugin |
| Viewer | [メニュー](menu.md) | CommandPlugin |
| | [Searchパネル](panel-search.md)・Query メニュー | FilterPlugin・SortPlugin |
| | [GridViewerパネル](panel-grid.md) | GridPlugin・OverlayPlugin・LayoutPlugin・LoaderPlugin |
| | [FileViewerパネル](panel-content-viewer.md) | ViewerPlugin・LoaderPlugin |
| | [MetaViewerパネル](panel-meta-viewer.md) | DataPlugin |
| | [Batch Renamerパネル](panel-batch-renamer.md) | RenamePlugin |
| | 独自のパネル | PanelPlugin |
| WebUI | サムネイル・画像の読み込み | LoaderPlugin |
| | 検索・絞り込み・並べ替え | FilterPlugin・SortPlugin |
