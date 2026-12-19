title: フィードバック・不具合の報告
lead: Wafer への意見・要望と、不具合の報告を受け付けています。

## 連絡先 {#contact data-alias="問い合わせ 連絡 送り先 GitHub Issues メール X Twitter 意見 要望 感想 質問"}

GitHub の Issues・メール・X のどれからでも送れます。

不具合の報告には GitHub の Issues をおすすめします。ほかの人も同じ不具合を検索でき、修正の進み具合も確認できます。

| 連絡先 | 向いている用途 |
|---|---|
| [GitHub の Issues](https://github.com/openkai0419/Wafer/issues) | 不具合の報告、機能の要望 |
| メール<br>k020g1442.okutsu＠gmail.com | 公開したくない内容の連絡 |
| [X](https://x.com/ookobara) | 感想、ちょっとした質問 |

※ GitHub の Issues に書くには GitHub のアカウントが必要です。書いた内容は誰でも見られます。

## 不具合を報告する {#report data-alias="バグ 不具合 エラー 報告 落ちる 動かない 書き方"}

不具合の報告には次のことを書いてください。分かる範囲でかまいません。

| 書くこと | 例 |
|---|---|
| Wafer のバージョン | 0.10.0 |
| したこと | GridViewerパネルで動画をダブルクリックした |
| 起きたこと | FileViewerパネルが黒いままで、動画が再生されない |
| 期待したこと | 動画が再生される |
| ログ | 不具合が起きたときの WARNING・ERROR の行 |

※ 画面の画像や動画があると、より伝わりやすくなります。

## バージョンを確認する {#version data-alias="バージョン 版 Version Info About"}

メニューの **Setting › Version Info** を選択すると、Wafer のバージョンが表示されます。

※ Python・Qt・PySide6 のバージョンも表示されます。報告には、表示された内容をすべて書いてください。

## ログを確認する {#log data-alias="ログ Log エラー 警告 WARNING ERROR 記録 コピー"}

Wafer の動作はログに記録されます。メニューの **Panel › Log** を選択すると、[Logパネル](panel-log.md)が表示されます。

**Level** で **WARNING** を選択すると、警告とエラーの行だけが表示されます。不具合が起きたときの行を選択してコピーし、報告に貼ってください。

※ Logパネルに表示されるのは直近の 2000 行までです。Wafer を終了すると消えます。

![Logパネルの Level で WARNING を選択したところ](log_level)

## ログファイルを確認する {#logfile data-alias="ログファイル 保存先 フォルダ クラッシュ 突然終了 落ちた crash"}

ログはファイルにも保存されます。Wafer が突然終了して Logパネルを確認できないときは、ログファイルを送ってください。

エクスプローラーのアドレスバーに **%LOCALAPPDATA%\Wafer\\.log** と入力すると、ログファイルのフォルダが開きます。ファイルはプロセスごとに分かれていて、新しいものから 10 件残ります。

突然終了したときの記録は **%LOCALAPPDATA%\Wafer\\.crashlog** のフォルダに保存されます。中身があるファイルを送ってください。

※ ログにはファイルのパスが含まれます。GitHub の Issues に貼る前に、見られて困る部分を消してください。
