title: duplicate
lead: 中身が同じファイルを見つけて記録し、まとめて探せるようにします。同じ写真のコピーがいくつもあるときの整理に役立ちます。
alias: 重複 コピー 同じファイル 同じ画像 ダブり ハッシュ 整理 使いどころ

## 含まれているプラグイン {#plugins data-alias="プラグイン 種類 一覧 有効 オン 使い始める"}

duplicate には、次の 2 つのプラグインが含まれています。インストールしなくても使えます。

| 種類 | 名前 |
|---|---|
| [ParserPlugin](kind-parser.md) | [Duplicate](#parser-duplicate)<br>[Full Hash](#parser-full-hash) |

初期設定ではどちらもオフです。重複を探すときは Duplicate Plugin を、より正確に見分けたいときは Full Hash Plugin も一緒にオンにします。次のように操作します。

1. [Plugin Manager Panel](panel-plugin-manager.md) の duplicate のカードで、使うプラグインにチェックを付けます。

    ※ くわしくは「[プラグインを有効にする](extensions.md#manager)」をご覧ください。

2. 下半分の **Collectors** Tab の **Per-Database Assignment** で、同じプラグインの行の、使うデータベースの列にチェックを付けます。

    ※ 両方にチェックを付けたプラグインが、収集に使われます。くわしくは「[収集に使うプラグインを選ぶ](metadata.md#collectors)」をご覧ください。

3. **Save** をクリックします。
4. **Restart Required** の画面の **Restart** をクリックします。

Wafer が再起動し、収集が始まります。収集が済んでいるファイルも調べます。

## ParserPlugin {#parser data-alias="収集 記録 重複"}

### Duplicate {#parser-duplicate data-default="オフ" data-alias="重複 has_duplicate has_same_name 同じ中身 同じ名前"}

#### 概要 {#parser-duplicate-summary}

同じ[データベース](folders.md#database)の中から、中身が同じファイルを見つけられるようにします。名前やフォルダが違っていても見つかります。結果は、[バックグラウンドの収集](metadata.md)で記録されます。

※ 中身が同じファイルとは、コピーしたファイルのように、データがまったく同じファイルのことです。見た目が似ている画像は、[Mapping Panel](panel-mapping.md) で探せます。

![Search Panel で duplicate.has_duplicate を検索し、中身が同じ写真だけを GridViewer Panel に並べたところ。Trip フォルダの写真と、Backup フォルダにあるそのコピーが、隣どうしに並んでいる](ext_duplicate)

#### 追加されるもの {#parser-duplicate-adds}

当てはまるファイルを選択すると、[MetaViewer Panel](panel-meta-viewer.md) に、次の項目が表示されます。値は、どちらも **1** です。2 つの項目は、**duplicate** という名前の別々のまとまりに分かれます。

| 項目 | 表示されるとき |
|---|---|
| **has_duplicate** | 中身が同じファイルが、ほかにもあるとき |
| **has_same_name** | 中身も名前も同じファイルが、ほかのフォルダにあるとき |

※ **has_same_name** では、ファイル名の大文字と小文字を区別しません。

#### できること {#parser-duplicate-actions}

中身が同じファイルだけを並べるときは、次のように操作します。

1. [Search Panel](panel-search.md) の **Filter** で、項目を **duplicate.has_duplicate** だけにします。

    ※ 項目を選択する手順について、くわしくは「[項目を選択して文字で検索する](search.md#text)」をご覧ください。

2. 入力欄に、数字の **1** を入力します。

選択しているフォルダの中の、中身が同じファイルがほかにもあるファイルが、[GridViewer Panel](panel-grid.md) に並びます。

※ コピーが別のフォルダにあるときは、両方を含むフォルダを [Folder Tree Panel](panel-folder-tree.md) で選択します。

- [Size でソート](search.md#sort)すると、中身が同じファイルどうしが近くに並びます。
- 名前も同じファイルだけに絞り込むときは、手順 1 の項目を **duplicate.has_same_name** だけにします。
- 重複したファイルを消して、中身が同じファイルがほかに無くなると、残ったファイルの **has_duplicate** も消えます。

### Full Hash {#parser-full-hash data-default="オフ" data-alias="ハッシュ BLAKE3 正確 確実 全体"}

#### 概要 {#parser-full-hash-summary}

中身が同じかどうかを、ファイル全体を読み取って判定できるようにします。オフのときは、短い時間で調べるために、ファイルの先頭・中央・末尾の一部だけを読み取ります。そのため、読み取らなかった部分だけが違うファイルは、中身が同じと判定されます。

#### できること {#parser-full-hash-actions}

- [Duplicate Plugin](#parser-duplicate) と一緒にオンにすると、重複をより正確に見つけられます。
- [タグ](metadata.md#kinds)が、一部だけが違うファイルに付かなくなります。オンにする前に付けたタグは、消えずに残ります。

※ ファイル全体を読み取るので、大きいファイルが多いと、初めの収集に時間がかかります。
