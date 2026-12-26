title: PanelPlugin
lead: Viewer にパネルを増やすプラグインです。
alias: パネル 画面 プラグイン

## 役割 {#role data-alias="役割 グループ パネル 増える 独自 画面"}

PanelPlugin は、「Viewer に独自のパネルを足すもの」のグループに入る種類で、新しいパネルを丸ごと 1 つ足します。インストールすると、表示できるパネルが増えます。

※ すでにあるパネルに機能を足すのは、[DataPlugin](kind-key_value_panel.md) や [RenamePlugin](kind-rename_source.md) などです。ほかの種類とグループについて、くわしくは「[種類の一覧](kinds.md)」をご覧ください。

## 使われる場所 {#where data-alias="メニュー Panel Menu Plugin 表示 開く Open Plugin Manager 配置"}

増えたパネルは、[メニュー](menu.md)の [**Panel**](commands-panel.md) の **Plugin** の下に並びます。選択すると、パネルが表示されます。もう一度選択すると閉じます。

Wafer に最初から入っている、組み込みの PanelPlugin のパネルは、同じメニューの **Builtin** の下に並びます。

※ [Plugin Manager Panel](panel-plugin-manager.md) の拡張機能のカードにある **Open** をクリックしても表示できます。プラグインをオフにしているときは、クリックできません。

※ 増えたパネルも、ほかのパネルと同じように Viewer のウィンドウに並べられます。くわしくは「[パネルを編集する](layout.md#edit)」をご覧ください。

![Panel のメニュー。拡張機能で増えたパネルは Plugin の下に並ぶ](kind_panel)

## この種類のプラグイン {#plugins data-alias="ExifTool Preview Florence-2 Settings AI Tagger Settings Mapping Metadata Filter Update Log Batch Renamer Database Manager Folder Manager Plugin Manager 組み込み"}

| 名前 | 拡張機能 | 初期設定 | 概要 |
|---|---|---|---|
| [ExifTool Preview](panel-exiftool-preview.md) | [exiftool](extension-exiftool.md) | オン | ファイルに書き込まれた情報の確認と、記録する項目の選択 |
| [Florence-2 Settings](panel-florence-2-settings.md) | [florence](extension-florence.md) | オン | AI が作る画像の説明文の設定 |
| [AI Tagger Settings](panel-ai-tagger-settings.md) | [wd14](extension-wd14.md) | オン | AI が画像に付けるタグの設定 |
| [Mapping](panel-mapping.md) | [mapping](extension-mapping.md) | オン | 似ているファイルが近くに並ぶマップの表示 |
| [Metadata Filter](panel-metadata-filter.md) | 組み込み | いつもオン | 収集する情報のうち、記録する項目の選択 |
| [Update](panel-update.md) | 組み込み | いつもオン | Wafer の更新 |
| [Log](panel-log.md) | 組み込み | いつもオン | 動作の記録の表示 |
| [Batch Renamer](panel-batch-renamer.md) | 組み込み | いつもオン | 複数のファイルの名前の変更 |
| [Database Manager](panel-database-manager.md) | 組み込み | いつもオン | データベースとソースフォルダの管理 |
| [Folder Manager](panel-folder-manager.md) | 組み込み | いつもオン | 条件に合うフォルダの確認と選択 |
| [Plugin Manager](panel-plugin-manager.md) | 組み込み | いつもオン | 拡張機能とプラグインの管理 |

※ GridViewer Panel や FileViewer Panel などの標準パネル（メニューの **Core** の下に並ぶパネル）は、プラグインではありません。
