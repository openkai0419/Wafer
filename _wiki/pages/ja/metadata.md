title: ファイル情報の収集
lead: 追加したフォルダのファイルから、名前・日時・サイズなどの情報をバックグラウンドで収集します。収集した情報は MetaViewer Panel で見られ、検索にも使えます。

## 収集した情報を見る {#view data-alias="見る 情報 file source 折りたたむ 検索欄 絞り込む コピー MetaViewer"}

ファイルの情報は、[MetaViewer Panel](panel-meta-viewer.md) で見られます。[GridViewer Panel](panel-grid.md) でファイルをダブルクリックして表示すると、そのファイルの情報が表示されます。

情報はまとまりごとに並びます。**file** と **source** は、どのファイルにもあるまとまりです（名前・パス・サイズ・日時など）。ほかのまとまりは、情報を集めたプラグインごとに並びます。まとまりの名前（1）をクリックすると、折りたたみと展開が切り替わります。

検索欄（2）のあるまとまりでは、入力した文字で項目と値を絞り込めます。

※ 検索欄のあるまとまりでは、行を右クリックすると、項目名や値をコピーできます。

※ 収集した情報は、[Search Panel](panel-search.md) で検索する情報として選択できます。くわしくは「[検索・絞り込み](search.md#keys)」をご覧ください。

![MetaViewer Panel。1 はまとまりの名前、2 は検索欄](meta_view)

## タグとメタデータの違い {#kinds data-alias="タグ メタデータ Tag Metadata 違い 印 色 緑 青 tag meta コピー パス"}

自分でファイルに付ける情報には、タグとメタデータの 2 種類があります。MetaViewer Panel では、**tag** と **meta** のまとまりに並びます。

タグは、中身が同じファイルすべて（コピーしたファイルなど）に付きます。メタデータは、そのパスのファイルだけに付きます。

まとまりの名前の左の印で、どちらの種類の情報かが分かります。▼ の右の緑の印（1）はタグと同じく中身に付く情報、青の印（2）はメタデータと同じくパスに付く情報です。この印は、収集した情報のまとまり（**color** など）にも付きます。

※ **tag**・**meta** の印の右上の橙の四角は、自分で追加するまとまりの印です。

※ Metadata Filter Panel などの画面の名前の Metadata は、収集した情報も含む、ファイルの情報全体を指します。

![MetaViewer Panel の tag・meta・color のまとまり。1 は緑の印、2 は青の印](meta_kinds)

## 収集に使うプラグインを選ぶ {#collectors data-alias="プラグイン 収集 有効 無効 オン オフ データベースごと Collector Parser Collectors Default for New Databases Per-Database Assignment Delete data"}

情報を集めるのは [CollectorPlugin](kind-collector.md)、集めた情報から別の情報を作るのは [ParserPlugin](kind-parser.md) です。どれを使うかを、データベースごとに選択できます。

[メニュー](menu.md)の [**Widgets › Plugin Manager**](commands-widgets.md#setting.plugin_manager) を選択し、[Plugin Manager Panel](panel-plugin-manager.md) の下にある **Collectors** Tab を表示します。**Per-Database Assignment**（1）で、データベースの列（画像では Photos）のチェックを付け外しします。

**Save**（2）をクリックすると変更が保存され、再起動の確認の画面が表示されます。確認の画面の **Restart** をクリックすると Wafer が再起動し、変更が反映されます。

※ 新しく追加するデータベースで使うプラグインは、上の **Default for New Databases** で選択します。

※ チェックを外して保存するときは、確認の画面が表示されます。**Delete data** で始まる項目にチェックを付けて **Confirm** をクリックすると、そのプラグインがそのデータベースで収集した情報が消えます。チェックを付けなければ情報は残り、もう一度チェックを付けるとそのまま使えます。

※ CollectorPlugin・ParserPlugin は、拡張機能をインストールすると増えます。くわしくは「[拡張機能のインストール](extensions.md)」をご覧ください。

![Plugin Manager Panel の Collectors Tab。1 は Per-Database Assignment、2 は Save](meta_collectors)

## 記録する項目を選ぶ {#filter data-alias="記録 項目 キー 除外 要らない 不要 歯車 Blacklist Whitelist ブラックリスト ホワイトリスト Filter Mode Block Re-collect Delete existing filtered data Metadata Filter"}

収集する情報のうち、記録する項目を選択できます。MetaViewer Panel の右上の歯車（1）をクリックすると、[Metadata Filter Panel](panel-metadata-filter.md) が表示されます。

上のタブ（2）でプラグインを選択し、**Filter Mode**（3）を選択します。**Blacklist (block selected)** では **Block**（4）にチェックを付けた項目を記録せず、**Whitelist (use selected only)** ではチェックを付けた項目だけを記録します。

**Save**（5）をクリックすると、確認の画面が表示されます。もう一度 **Save** をクリックすると保存されます。

※ 確認の画面の **Delete existing filtered data** は、記録しなくなった項目の情報を消します。**Re-collect** は、そのプラグインで収集し直して、記録するようになった項目を加えます。どちらも、変えた内容に合わせて初めからチェックが付いています。情報を残したいときは、チェックを外して **Save** をクリックします。

※ **Save** の前に **Revert** をクリックすると、変更が取り消されます。

※ 設定は、すべてのデータベースで共通です。Search Panel の **Filter**（検索する情報を選ぶ）とは別の設定で、ここで外した項目は記録されません。

※ [メニュー](menu.md)の [**Widgets › Metadata Filter**](commands-widgets.md#setting.metadata_filter) を選択しても表示されます。

![MetaViewer Panel の歯車と Metadata Filter Panel。1 は歯車、2 はプラグインのタブ、3 は Filter Mode、4 は Block、5 は Save](meta_filter)

## タグ・メタデータを追加する {#add data-alias="追加 付ける タグ メタデータ Add tag or metadata Type Key Value"}

ファイルに、タグとメタデータを追加できます。MetaViewer Panel の右上の ＋（1）をクリックすると、**Add tag or metadata** の画面が表示されます。

**Type**（2）でタグ（**Tag (links to filehash)**）かメタデータ（**Metadata (links to path)**）を選択します。**Key**（3）に項目名、**Value**（4）に値を入力し、**Save**（5）をクリックすると追加されます。

※ 追加した項目は、Search Panel で検索する情報として選択できます。

![MetaViewer Panel の ＋ と、クリックすると表示される Add tag or metadata の画面](meta_add)

## 値を変更する・上書きされないようにする {#edit data-alias="編集 変更 書き換え ロック 上書き 固定 Lock Unlock Edit"}

検索欄のあるまとまり（**tag**・**meta** と、**exiftool** など収集した情報のまとまり）の値を変更できます。行をダブルクリックすると、値を変更する画面が表示されます。

**Value**（1）の値を書き換えます。**Lock**（2）にチェックを付けると、収集し直してもその値は上書きされません。**Save**（3）をクリックすると、変更が保存されます。

※ 行を右クリックし、メニューの **Edit…** を選択しても表示されます。同じメニューの **Lock**・**Unlock** でも、**Lock** を付け外しできます。

![MetaViewer Panel の行をダブルクリックすると表示される画面。1 は Value、2 は Lock、3 は Save](meta_edit)

## タグ・メタデータを消す {#delete data-alias="削除 消す 取り除く Delete Only from this file From All databases + filter"}

タグ・メタデータと、収集した情報の項目を消せます。値を変更する画面の **Delete** をクリックすると、確認の画面が表示されます。**Only from this file** をクリックすると、そのファイルの項目が消えます（タグは、中身が同じファイルからも消えます）。

※ **Lock** した値は消せません。先に、行を右クリックし、メニューの **Unlock** を選択します。

※ 行を右クリックし、メニューの **Delete…** を選択しても、確認の画面が表示されます。

※ **From All databases + filter** は、タグ・メタデータでは押せません。収集した情報の項目でクリックすると、すべてのデータベースからその項目が消え、それからは記録されなくなります（Metadata Filter Panel の設定が変わります）。

![値を変更する画面の Delete と、クリックすると表示される確認の画面](meta_delete)
