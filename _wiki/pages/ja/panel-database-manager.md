title: Database Manager Panel
lead: ソースフォルダ（Wafer に追加したフォルダ）や、除外するフォルダを、データベースごとにまとめて変更します。収集した情報を消したり、収集し直したりもできます。

## Database Manager Panel の画面 {#screen data-alias="画面 見かた 表示 開く Paths Data Databases Source Folders Ignored Folders Ignore Patterns Save Revert"}

[メニュー](menu.md)の [**Widgets › Database Manager**](commands-widgets.md#setting.database_manager) を選択すると表示されます。**Paths** Tab には、次のものが並びます。

- **Databases**（1）：データベースの一覧です。選択したデータベースの内容が、下の 3 つの一覧に表示されます。
- **Source Folders**（2）：ソースフォルダの一覧です。
- **Ignored Folders**（3）：ソースフォルダの中で、除外したフォルダの一覧です。
- **Ignore Patterns**（4）：除外するファイルやフォルダの、パスのパターンの一覧です。
- **Save**・**Revert**（5）：**Source Folders**・**Ignored Folders**・**Ignore Patterns** の変更を保存するか、取り消します。

**Data** Tab には、収集した情報の件数が表示されます。

![Database Manager Panel の Paths Tab。データベースの一覧（1）、ソースフォルダ（2）、除外したフォルダ（3）、除外するパターン（4）、保存と取り消し（5）](dbm_screen)

## ソースフォルダ・除外するフォルダを変更する {#paths data-alias="追加 外す 除外 パターン 拡張子 貼り付け Ctrl+V コピー まとめて 複数 別のデータベース Source Folders Ignored Folders Ignore Patterns"}

一覧の下の ＋ で追加し、－ で選択した行を外して、**Save** をクリックします。手順について、くわしくは「[Database Manager Panel で変更する](folders.md#manager)」をご覧ください。

たくさんのフォルダは、パスを貼り付けてまとめて追加できます。

1. メモ帳などに、追加するフォルダのパスを 1 行に 1 つずつ書いてコピーする
2. **Source Folders** か **Ignored Folders** の一覧をクリックする
3. Ctrl + V を押す

    貼り付けたフォルダが一覧に加わります。

    ※ 無いフォルダのパス、ファイルのパス、すでに一覧にあるパスは加わりません。エクスプローラーの **パスのコピー** でコピーすると、パスの前後に " が付きます。" が付いたままでは加わらないので、消してください。

4. **Save** をクリックする

変更が、[Folder Tree Panel](panel-folder-tree.md) に反映されます。

! 外したフォルダの中のファイルと、除外したファイルは、収集した情報が消えます（元に戻すと、収集し直されます）。自分で付けたメタデータとマーク（ファイルに付ける色の印）も消え、元に戻しても戻りません。**Lock** した値も消えます。自分で付けたタグも、しばらくあとの自動の整理（[**Cleanup and Optimize**](commands-workspace.md#tray.cleanup_optimize)）で消えます。

※ 一覧の行を選択して Ctrl + C を押すと、パスをコピーできます。別のデータベースの一覧に貼り付けると、同じフォルダを追加できます。

※ **Save** の前に別のデータベースを選択しても、変更は残っています。**Save** をクリックすると、すべてのデータベースの変更が保存され、**Revert** をクリックすると、すべて取り消されます。

パス全体（D:/Photos/a.tmp など）が **Ignore Patterns** のパターンに合うファイルとフォルダは、除外されます。\* は 0 文字以上のどんな文字にも合います。フォルダの区切りは / で書き、英字の大文字と小文字は区別されます。

| パターンの例 | 除外されるもの |
|---|---|
| `*.tmp` | 名前が .tmp で終わるファイルとフォルダ |
| `*/Thumbs.db` | 名前が Thumbs.db のファイルとフォルダ |
| `*cache*` | パスに cache が含まれるファイルとフォルダ |

※ ? は 1 文字の代わりになり、[ ] は中のどれか 1 文字に合います。名前の中の [ という文字は、`[[]` と書きます（a[1].jpg なら `*/a[[]1].jpg`）。

## データベースを追加・削除する {#database data-alias="データベース 追加 作成 削除 消す Create Database Delete Database"}

- 追加：**Databases** の ＋ をクリックし、名前を入力して **Create** をクリックします。
- 削除：**Databases** でデータベースを選択し、－ をクリックして、確認の画面の **Delete** をクリックします。

どちらも、**Save** をクリックしなくても反映されます。

! 削除したデータベースは元に戻せません。ソースフォルダの一覧、収集した情報、自分で付けたタグ・メタデータ・マークも消えます。

※ パソコン上のフォルダとファイルは削除されません。

※ データベースが 1 つだけのときは削除できません。

※ データベースの使い分けかたについて、くわしくは「[データベースを使い分ける](folders.md#database)」をご覧ください。

## 収集した情報を消す・収集し直す {#data data-alias="Data Collected Data Collectors Parsers Prefix MetaInfo Tags Status Active Disabled Delete Recollect Apply 件数 容量 再収集 減らす 消す"}

**Data** Tab では、収集した情報を、プラグインごとに消したり、収集し直したりできます。使わなくなったプラグインの情報だけを消したいときに使います。

プラグインは、ファイルから情報を集める **Collectors** と、集めた情報から別の情報を作る **Parsers** の 2 つの表に分かれて並びます。列はどちらも同じです。

| 列 | 内容 |
|---|---|
| **Database** | データベースの名前 |
| **Prefix** | 情報を集めたプラグインの名前。mark は自分で付けたマーク、空の行は自分で追加したタグ・メタデータ |
| **MetaInfo** | ファイルごとに記録した情報の件数 |
| **Tags** | 中身が同じファイルに共通で記録した情報の件数 |
| **Status** | **Active** は収集に使っているプラグイン、**Disabled** は [Collectors Tab](metadata.md#collectors) でチェックを外したプラグイン。アンインストールしたプラグイン、拡張機能のカードでチェックを外したプラグイン、マーク、自分で追加したタグ・メタデータの行は空 |

1. **Data** Tab をクリックする
2. プラグインの行で、消すときは **Delete**、消さずに収集し直すときは **Recollect** にチェックを付ける

    ※ **Recollect** を選択できるのは、**Active** の行だけです。**Active** の行は、**Delete** だけでも、消えたあとに収集し直されます。

3. **Apply** をクリックする
4. 確認の画面の **Apply** をクリックする

チェックを付けた情報が消えるか、収集し直されます。件数の表示も変わります。動画では、**Delete** と **Recollect** の両方にチェックを付けて、消してから収集し直しています。

※ **Active** の行の情報を消したままにするには、手順の前に [Plugin Manager Panel](panel-plugin-manager.md) で、そのプラグインを収集に使わないようにします。くわしくは「[収集に使うプラグインを選ぶ](metadata.md#collectors)」をご覧ください。

! **Prefix** が mark の行を消すと、自分で付けたマークが消え、元に戻せません。

! **Prefix** が zip の行を消すと、ZIP ファイルの中のファイルが表示されなくなります。収集し直すと表示されますが、自分で付けたメタデータとマークは、[Lock](metadata.md#edit) していても消え、元に戻せません。

※ **Prefix** が zip 以外の行では、Lock した値は消えずに残ります。

※ 右上の回転矢印のアイコンは、件数の表示を更新します。付けたチェックは外れます。

※ 自分で追加したタグ・メタデータでも、項目名に . を含むものは、. より前と同じ名前の行に入ります。たとえば exiftool.memo という項目は、**Prefix** が exiftool の行を消すと、いっしょに消えます。

※ **Prefix** が空の行は、**Delete** を選択できません。自分で追加したタグ・メタデータを消す手順について、くわしくは「[タグ・メタデータを消す](metadata.md#delete)」をご覧ください。

![Data Tab で exiftool の Delete と Recollect にチェックを付け、Apply をクリックすると、情報が消えてから収集し直されるところ](dbm_recollect)
