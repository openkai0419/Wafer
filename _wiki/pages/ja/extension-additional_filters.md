title: additional_filters
lead: 日時の範囲と正規表現で、ファイルを絞り込めます。いつごろのファイルかを覚えているときや、ファイル名の付け方に決まりがあるときに、まとめて探せます。
alias: 日付 日時 期間 更新日時 作成日時 撮影日 正規表現 regex Datetime 絞り込み 使いどころ

## 含まれているプラグイン {#plugins data-alias="プラグイン 種類 一覧"}

additional_filters には、次の 2 つのプラグインが含まれています。拡張機能をインストールしなくても使えます。

※ それぞれのオンとオフは、[Plugin Manager Panel](panel-plugin-manager.md) で切り替えられます。くわしくは「[プラグインを有効にする](extensions.md#manager)」をご覧ください。

| 種類 | 名前 |
|---|---|
| [FilterPlugin](kind-filter.md) | [Datetime](#filter-date-range)<br>[Regex](#filter-regex) |

## FilterPlugin {#filter data-alias="絞り込み 検索 条件"}

### Datetime {#filter-date-range data-default="オン" data-alias="日付 日時 期間 範囲 Last Between Today modified created collected 最近 今日 今週 先月 カレンダー"}

#### 概要 {#filter-date-range-summary}

[Search Panel](panel-search.md) に、日時で絞り込む Datetime の行を追加できるようにします。「直近 7 日」のような今日までの期間か、「2024 年 1 月 1 日から 12 月 31 日」のような日付の範囲を指定できます。

![Search Panel の ＋ から Datetime を選択し、Last を Between に変更して 2024/01/01 から 2024/12/31 を指定すると、2024 年に更新したファイルに絞り込まれるところ。最後に × で条件を消している](ext_filters_datetime)

#### 追加されるもの {#filter-date-range-adds}

[Search Panel](panel-search.md) の ＋ のメニューに **Datetime** が加わります。選択すると Datetime の行が加わり、次の部品が左から並びます。

| 部品 | 動作 |
|---|---|
| 項目のプルダウン | どの日時で絞り込むかを選択する。初めは **modified**（更新日時） |
| **Last**・**Between** のプルダウン | 期間の長さで指定するか（**Last**）、日付の範囲で指定するか（**Between**）を選択する。初めは **Last** |
| **Last** の数と単位 | 期間の長さ。1〜999 の **hours**・**days**・**weeks**・**months**・**years**。初めは 7 **days** |
| **from** の日付 | 期間の最後の日。この日から過去へ数える。初めは **Today**（今） |
| **Between** の 2 つの日付（間に **to**） | 範囲の両端の日。初めは左が **Today**（今日）、右が空欄 |

※ 上に Datetime の行があるときは、その行と同じ項目で始まります。

#### できること {#filter-date-range-actions}

ある期間のファイルに絞り込むときは、次のように操作します。

1. [Search Panel](panel-search.md) のいちばん下の行の右の ＋ をクリックし、メニューから **Datetime** を選択します。
2. **Last** と表示されたプルダウンから **Between** を選択します。
3. **to** の左の日付の **Today** を消し、`2024/01/01` のように初めの日を入力して、Enter キーを押します。

    ※ 月と日は、`01` のように 2 けたで入力します。`2024/1/1` のようなほかの形で入力すると、空欄になります。

4. **to** の右の日付に、終わりの日を入力して、Enter キーを押します。

両端の日を含む、その期間のファイルに絞り込まれます。

- 日付は、右の ▼ で開くカレンダーからも選択できます。カレンダーの **Today** で今日、**Clear** で空欄になります。
- 2 つの日付は、左右どちらが古くてもかまいません。片方を空欄にすると、左だけならその日まで、右だけならその日からのファイルに絞り込まれます。
- **created**（作成日時）・**collected**（Wafer が最初に登録した日時）でも絞り込めます。[exiftool](extension-exiftool.md) をインストールすると、写真の撮影日時（**[exiftool] ExifIFD:DateTimeOriginal**）も、項目のプルダウンに並びます。
- **Last** で **from** に日付を入力すると、その日を含めて過去へ数えます。たとえば 7 **days** と `2024/12/31` では、2024 年 12 月 25 日から 31 日までのファイルに絞り込まれます。
- ほかの条件と組み合わせられます。くわしくは「[条件を組み合わせる](search.md#combine)」をご覧ください。

### Regex {#filter-regex data-default="オン" data-alias="正規表現 regular expression パターン Aa 大文字 小文字 連番 番号"}

#### 概要 {#filter-regex-summary}

[Search Panel](panel-search.md) に、正規表現で絞り込む Regex の行を追加できるようにします。正規表現は、文字の並び方を記号で表す書き方です。「photo_1010 から photo_1039」のような番号の範囲も、1 つの条件で探せます。

![Search Panel の ＋ から Regex を選択し、photo_10[1-3] と入力すると、photo_1010 から photo_1039 のファイルに絞り込まれるところ。最後に × で条件を消している](ext_filters_regex)

#### 追加されるもの {#filter-regex-adds}

[Search Panel](panel-search.md) の ＋ のメニューに **Regex** が加わります。選択すると Regex の行が加わり、次の部品が左から並びます。

| 部品 | 動作 |
|---|---|
| **Filter** | どの項目から探すかを選択する。上にあるいちばん近い Text か Regex の行と同じ項目で始まる |
| **Aa** | オンにすると、英字の大文字と小文字を区別しない。初めはオフ |
| 入力欄（**Enter regex pattern...**） | 正規表現を入力する |

※ 上に Regex の行があるときは、**Aa** も同じ設定で始まります。

#### できること {#filter-regex-actions}

- 入力した正規表現に合う部分が、項目のどこかにあるファイルに絞り込まれます。たとえば `[1-3]` は 1〜3 のどれか 1 文字を表すので、`photo_10[1-3]` は、`photo_10` の後に 1〜3 が続く photo_1010 から photo_1039 に合います。
- `\d` は数字 1 文字、`+` は直前の文字の 1 回以上のくり返し、`^` は文字の並びの先頭、`$` は終わりを表します。**Filter** で **name** を選択すると、`^photo` は photo で始まるファイル名に合います。
- **Filter** で項目を選択すると、ファイル名やプロンプトなど、収集したどの情報からも探せます。項目を選択する手順は、[Text の行](search.md#text)と同じです。
- ほかの条件と組み合わせられます。くわしくは「[条件を組み合わせる](search.md#combine)」をご覧ください。

※ 書き方は、プログラミング言語 Python の正規表現と同じです。くわしくは「[正規表現 HOWTO](https://docs.python.org/ja/3/howto/regex.html)」をご覧ください。

※ 書きかけで正規表現として正しくない間は、この条件は使われません。
