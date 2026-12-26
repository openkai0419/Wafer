title: ファイル情報の収集
lead: ソースフォルダのファイルから、名前・日時・サイズなどの情報をバックグラウンドで収集します。収集した情報は MetaViewer Panel で見られ、検索にも使えます。

## 収集した情報を見る {#view data-alias="見る 情報 file source 折りたたむ 検索欄 絞り込む コピー MetaViewer"}

[GridViewer Panel](panel-grid.md) でファイルをダブルクリックすると、そのファイルの情報が [MetaViewer Panel](panel-meta-viewer.md) に表示されます。

情報はまとまりごとに並びます。**file** と **source** はどのファイルにもあるまとまり（名前・パス・サイズ・日時など）、**tag**・**meta** は自分で追加する情報、ほかは情報を集めたプラグインごとのまとまりです。

まとまりの名前（1）をクリックすると、折りたたみと展開が切り替わります。まとまりによっては名前の下に検索欄（2）があり、文字を入力すると、項目と値を絞り込めます。

※ 検索欄のあるまとまりでは、行を右クリックすると、項目名や値をコピーできます。

※ 収集した情報は、[Search Panel](panel-search.md) で検索に使えます。くわしくは「[項目を選択して文字で検索する](search.md#text)」をご覧ください。

![MetaViewer Panel。1 はまとまりの名前、2 は検索欄](meta_view)

## タグとメタデータを見分ける {#kinds data-alias="タグ メタデータ Tag Metadata 違い 印 色 緑 青 tag meta コピー パス"}

自分でファイルに付ける情報には、タグとメタデータがあります。タグは中身が同じファイルすべて（コピーしたファイルなど）に付き、メタデータはそのパスのファイルだけに付きます。中身が同じファイルすべてに付けたいならタグ、そのファイルだけならメタデータを選択します。

MetaViewer Panel では、まとまりの名前の左の印で見分けます。▼ の右の緑の印（1）はタグと同じく中身に付く情報、青の印（2）はメタデータと同じくパスに付く情報です。

※ この印は、収集した情報のまとまり（**color** など）にも付きます。**tag**・**meta** の印の右上の橙の四角は、自分で項目を追加するまとまりの印です。

※ [Metadata Filter Panel](panel-metadata-filter.md) などの画面の名前の Metadata は、収集した情報も含む、ファイルの情報全体を指します。

![MetaViewer Panel の tag・meta・color のまとまり。1 は緑の印、2 は青の印](meta_kinds)

## 収集に使うプラグインを選ぶ {#collectors data-alias="プラグイン 収集 有効 無効 オン オフ データベースごと Collector Parser Collectors Default for New Databases Per-Database Assignment Delete data"}

情報を集めるプラグインを、データベースごとにオン・オフできます。

1. [メニュー](menu.md)の [**Widgets › Plugin Manager**](commands-widgets.md#setting.plugin_manager) を選択する

    [Plugin Manager Panel](panel-plugin-manager.md) が表示されます。

2. 下半分の **Collectors** Tab を表示する
3. **Per-Database Assignment** で、データベースの列（動画では Photos）のチェックを付け外しする
4. **Save** をクリックする

    ※ チェックを外したときは、**Confirm Disable** の画面が表示されます。**Delete data** で始まる項目にチェックを付けずに **Confirm** をクリックすると、収集した情報は残ります。

5. **Restart Required** の画面の **Restart** をクリックする

Wafer が再起動し、チェックを付けたプラグインで情報を集めます。

※ 新しく追加するデータベースで使うプラグインは、上の **Default for New Databases** で選択します。

※ プラグインは、拡張機能をインストールすると増えます。くわしくは「[拡張機能のインストール](extensions.md)」をご覧ください。

![Collectors Tab で Photos の列にチェックを付け、Save と Restart をクリックすると、Wafer が再起動するところ](meta_collectors)

## 記録する項目を選ぶ {#filter data-alias="記録 項目 キー 除外 要らない 不要 歯車 Blacklist Whitelist ブラックリスト ホワイトリスト Filter Mode Block Re-collect Delete existing filtered data Metadata Filter"}

収集する情報のうち、記録する項目を選択できます。

1. MetaViewer Panel の右上の歯車をクリックする

    [Metadata Filter Panel](panel-metadata-filter.md) が表示されます。

2. 上のタブでプラグインを選択する
3. **Filter Mode** で **Whitelist (use selected only)** を選択する

    ※ 初期設定の **Blacklist (block selected)** では、チェックの列の名前が **Block** になり、チェックを付けた項目が記録されなくなります。

4. **Uncheck All** をクリックする

    ※ Whitelist を選択すると、それまで記録していた項目すべてにチェックが付きます。前に記録しないようにした項目があると、ボタンは **Check All** になっています。一度クリックすると **Uncheck All** に変わります。

5. 記録する項目の **Use** にチェックを付ける
6. **Save** をクリックする
7. 確認の画面の **Save** をクリックする

    ※ **Delete existing filtered data** には、初めからチェックが付いています。記録しなくなった項目の情報を残したいときは、チェックを外します。

以降は、チェックを付けた項目だけが記録されます。

! **Delete existing filtered data** にチェックを付けて保存すると、記録しなくなった項目の情報が、すべてのデータベースから消えます。自分で変更した値も消え、収集し直しても戻りません。残したい値は、先に **Lock** します（「値を変更する・上書きされないようにする」）。

※ 設定は、すべてのデータベースで共通です。Search Panel の **Filter**（「[項目を選択して文字で検索する](search.md#text)」）とは別の設定です。

※ [メニュー](menu.md)の [**Widgets › Metadata Filter**](commands-widgets.md#setting.metadata_filter) を選択しても表示されます。

![MetaViewer Panel の歯車で Metadata Filter Panel を表示し、プラグインのタブで Whitelist を選択し、Uncheck All のあと項目の Use にチェックを付けて保存するところ](meta_filter)

## タグ・メタデータを追加する {#add data-alias="追加 付ける タグ メタデータ Add tag or metadata Type Key Value"}

1. MetaViewer Panel の右上の ＋ をクリックする
2. **Type** でタグ（**Tag (links to filehash)**）かメタデータ（**Metadata (links to path)**）を選択する

    ※ 初めは **Tag (links to filehash)** が選択されています。

3. **Key** に項目名を入力する
4. **Value** に値を入力する
5. **Save** をクリックする

MetaViewer Panel に表示しているファイルの **tag** か **meta** のまとまりに、追加した項目が並びます。

※ 追加した項目も、Search Panel で検索に使えます。

![MetaViewer Panel の ＋ から、Key に flower、Value に tulip を入力して追加すると、tag のまとまりに並ぶところ](meta_add)

## 値を変更する・上書きされないようにする {#edit data-alias="編集 変更 書き換え ロック 上書き 固定 Lock Unlock Edit"}

1. 検索欄のあるまとまり（**tag**・**meta** や **exiftool** など）の行をダブルクリックする
2. **Value** の値を書き換える

    ※ **Key** の項目名も変更できます。

    ※ **Lock** にチェックを付けると、収集し直してもその値は上書きされません。
    **tag**・**meta** の値はもともと上書きされませんが、Lock すると Unlock するまで削除できなくなります。

3. **Save** をクリックする

その行の値が変わります。

※ 行を右クリックし、メニューの **Edit…** を選択しても、同じ画面が表示されます。**Lock**・**Unlock** も同じメニューにあります。

![tag の flower の行をダブルクリックし、Value を rose に書き換えて保存するところ](meta_edit)

## タグ・メタデータを消す {#delete data-alias="削除 消す 取り除く Delete Only from this file From All databases + filter"}

1. 消す行をダブルクリックする

    ※ **Lock** した値は消せません。先に、行を右クリックし、メニューの **Unlock** を選択します。

2. **Delete** をクリックする

3. 確認の画面の **Only from this file** をクリックする

そのファイルから、その項目が消えます。タグは、中身が同じファイルからも消えます。

※ 行を右クリックし、メニューの **Delete…** を選択しても消せます。

! 確認の画面の **From All databases + filter** は、すべてのデータベースの、すべてのファイルからその項目を消します。自分で付けた値や変更した値も消え、戻せません（**Lock** した値は残ります）。

※ **From All databases + filter** は、**tag**・**meta** のまとまりの項目では選択できません。消した項目は「記録する項目を選ぶ」の記録しない項目に加わります。

![tag の flower の行をダブルクリックし、Delete と Only from this file をクリックして消すところ](meta_delete)
