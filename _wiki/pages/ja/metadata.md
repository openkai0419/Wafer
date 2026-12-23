title: ファイル情報の収集
lead: 追加したフォルダのファイルから、名前・日時・サイズなどの情報をバックグラウンドで収集します。収集した情報は MetaViewer Panel で見られ、検索にも使えます。

## 収集した情報を見る {#view data-alias="見る 情報 メタデータ タグ Tag Metadata file source 折りたたむ コピー 印 MetaViewer"}

[GridViewer Panel](panel-grid.md) でファイルをダブルクリックして表示すると、[MetaViewer Panel](panel-meta-viewer.md) にそのファイルの情報が表示されます。情報はまとまりごとに並び、まとまりの名前をクリックすると折りたたまれます。

**file** と **source** は、どのファイルにもあるまとまりです（名前・パス・サイズ・日時など）。ほかのまとまりは、情報を集めたプラグインごとに並びます（拡張機能 [exiftool](extension-exiftool.md) の撮影日時など）。

自分で付ける情報には、タグ（Tag。まとまりの名前は **tag**）とメタデータ（Metadata。まとまりの名前は **meta**）の 2 種類があります。タグは、中身が同じファイルすべて（コピーしたファイルなど）に付きます。メタデータは、そのパスのファイルだけに付きます。まとまりの印は、タグのように中身に付く情報（緑）か、メタデータのようにパスに付く情報（青）かを表します。収集した情報のまとまりにも付きます。

※ **tag**・**meta** など、検索欄のあるまとまりでは、入力した文字で項目と値を絞り込めます。

※ 行を右クリックすると、項目名や値をコピーできます。

※ 収集した情報とタグ・メタデータは、[Search Panel](panel-search.md) で検索する情報として選択できます。くわしくは「[検索・絞り込み](search.md#keys)」をご覧ください。

![MetaViewer Panel。file・source の下に、タグ（tag）とメタデータ（meta）のまとまりが並ぶ](meta_view)

## 収集に使うプラグインを選ぶ {#collectors data-alias="プラグイン 収集 有効 無効 オン オフ データベースごと Collector Parser Collectors Default for New Databases Per-Database Assignment Delete data"}

情報を集めるのは [CollectorPlugin](kind-collector.md)、集めた情報から別の情報を作るのは [ParserPlugin](kind-parser.md) です。どれを使うかは、データベースごとに選択できます。

[メニュー](menu.md)の [**Widgets › Plugin Manager**](commands-widgets.md#setting.plugin_manager) を選択し、[Plugin Manager Panel](panel-plugin-manager.md) の下にある **Collectors** Tab で設定します。**Default for New Databases**（1）は、新しく追加するデータベースで使う CollectorPlugin・ParserPlugin の初期設定です。**Per-Database Assignment**（2）では、データベースごとに使う CollectorPlugin・ParserPlugin を選択します。

**Save**（3）をクリックすると変更が保存され、再起動の確認の画面が表示されます。**Restart** をクリックすると Wafer が再起動し、変更が反映されます。

※ **Per-Database Assignment** でチェックを外して保存するときは、確認の画面が表示されます。**Delete data** をオンにすると収集した情報が消え、そのプラグインをもう一度有効にしたときに収集し直されます。**Delete data** がオフなら情報は残り、もう一度有効にするとそのまま使えます。

※ CollectorPlugin・ParserPlugin は、拡張機能をインストールすると増えます。くわしくは「[拡張機能のインストール](extensions.md)」をご覧ください。

![Plugin Manager Panel の Collectors Tab。1 は Default for New Databases、2 は Per-Database Assignment、3 は Save](meta_collectors)

## 記録する項目を選ぶ {#filter data-alias="記録 項目 キー 除外 要らない 不要 歯車 Blacklist Whitelist ブラックリスト ホワイトリスト Filter Mode Re-collect Metadata Filter"}

収集する情報のうち、記録する項目を選択できます。MetaViewer Panel の右上の歯車をクリックすると、[Metadata Filter Panel](panel-metadata-filter.md) が表示されます。

プラグインごとのタブで **Filter Mode** を選択し、項目にチェックを付けます。**Blacklist (block selected)** ではチェックを付けた項目を記録せず、**Whitelist (use selected only)** ではチェックを付けた項目だけを記録します。**Save** をクリックすると確認の画面が表示され、もう一度 **Save** をクリックすると保存されます。

※ 確認の画面で **Delete existing filtered data** をオンにすると、記録しなくなった項目の情報が消えます。**Re-collect** をオンにすると、記録するようになった項目を収集し直します。

※ **Save** の前に **Revert** をクリックすると、変更が取り消されます。

※ 設定は、すべてのデータベースで共通です。

※ [メニュー](menu.md)の [**Widgets › Metadata Filter**](commands-widgets.md#setting.metadata_filter) を選択しても表示されます。

![Metadata Filter Panel](meta_filter)

## タグや情報を編集する {#edit data-alias="追加 付ける 編集 変更 削除 消す ロック 上書き Lock Unlock Add tag or metadata Edit Delete Only from this file"}

MetaViewer Panel の右上の ＋ をクリックすると、**Add tag or metadata** の画面が表示されます。**Type** でタグ（**Tag (links to filehash)**）かメタデータ（**Metadata (links to path)**）を選択し、**Key** に項目名、**Value** に値を入力して **Save** をクリックします。

**tag**・**meta** など、検索欄のあるまとまりの行をダブルクリックすると、値を変更する画面が表示されます。**Lock** にチェックを付けた値は、収集し直しても上書きされません。**Delete** をクリックし、**Only from this file** をクリックすると、そのファイルの項目が消えます（タグは、中身が同じファイルからも消えます）。Lock した値は消せないので、先にメニューの **Unlock** を選択します。

※ 行を右クリックし、メニューの **Edit…**・**Lock**・**Delete…** を選択しても、同じように操作できます。

※ 収集した情報の項目を消すときに **From All databases + filter** をクリックすると、すべてのデータベースからその項目が消え、それからは記録されなくなります（Metadata Filter Panel の設定が変わります）。

![MetaViewer Panel の ＋ で表示される Add tag or metadata の画面](meta_add)
