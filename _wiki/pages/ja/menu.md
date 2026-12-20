title: メニューの使い方
lead: Wafer のほとんどの操作はメニューから呼び出せます。

## メニューを表示する {#open data-alias="メニューを開く 出す 右クリック 右クリックメニュー ハンバーガー 三本線 All Menu menu"}

[Toolbarパネル](panel-toolbar.md)のメニューボタンをクリックすると、メニューが表示されます。[GridViewerパネル](panel-grid.md)と [FileViewerパネル](panel-content-viewer.md)では右クリックでも同じメニューを表示できます。

※ [Folder Treeパネル](panel-folder-tree.md)では右クリックでフォルダ用のメニューが表示されます。

※ メニューの呼び出しはほかのボタンやキーにも割り当てられます。くわしくは「[操作の割り当て](bindings.md)」をご覧ください。

![メニューボタンをクリックしてメニューを表示したところ](menu)

## 項目を選択する {#choose data-alias="サブメニュー 選択 たどる 矢印 表記 見方"}

項目にカーソルを合わせると、下の階層の項目が表示されます。この wiki では選択する順に「›」で区切って表記します。たとえばメニューの **Widgets › Plugin Manager** を選択すると、[Plugin Managerパネル](panel-plugin-manager.md)が表示されます。

右端にボタンのある項目では、ボタンをクリックするとオプションの画面が表示されます。**Execute** をクリックすると、そのオプションで 1 回だけ実行します。オプションは保存されません。**Save** をクリックするとオプションが保存され、次からはそのオプションで実行されます。

![メニューの Widgets を開き、Plugin Manager を選択するところ](menu_choose)

## メニューの項目 {#items data-alias="File Selection Query Widgets Panel Workspace Process Setting 項目 一覧 種類"}

| 項目 | 内容 |
|---|---|
| File | ファイルの表示、コピー、名前の変更など |
| Selection | 選択したファイルの表示、マーク、名前の一括変更、ファイル情報の再収集 |
| Query | 検索・絞り込み・並べ替え |
| Widgets | パネルごとの機能、Plugin Managerパネルなど管理用のパネルの表示 |
| Panel | パネルの表示／非表示、画面レイアウトの変更 |
| Workspace | データベースと画面レイアウトの切り替え |
| Process | Viewer・WebUI の起動、Wafer の再起動と終了 |
| Setting | 操作の割り当て、表示言語などの設定 |

※ メニューにある操作は目次の「コマンド」でまとまりごとに説明しています。
