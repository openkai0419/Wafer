title: CommandPlugin
lead: メニューのコマンドを増やすプラグインです。
alias: コマンド メニュー 操作 プラグイン

## 役割 {#role data-alias="役割 グループ コマンド メニュー 増える 操作 ショートカット"}

CommandPlugin は、「Viewer の操作を増やすもの」のグループに入る種類です。インストールすると、[メニュー](menu.md)で選択できるコマンドが増えます。

※ ほかの種類とグループについて、くわしくは「[種類の一覧](kinds.md)」をご覧ください。

## 使われる場所 {#where data-alias="メニュー Widgets Selection サブメニュー キーボード マウス 割り当て"}

拡張機能のコマンドは、メニューの **Widgets** や **Selection** の中に、サブメニューとして加わります。たとえば、拡張機能 [video](extension-video.md) をインストールすると、**Widgets** に **Video** が加わります。

増えたコマンドも、キーボードやマウスの操作に割り当てられます。くわしくは「[操作の割り当て](bindings.md)」をご覧ください。

![メニューの Widgets。拡張機能 video の CommandPlugin で Video が加わっている](kind_command)

## プラグインの使われ方 {#use data-alias="Command Order 順番 Order 並び"}

すべての CommandPlugin のコマンドが、メニューに並びます。複数の CommandPlugin が同じ場所のメニューにコマンドを加えると、1 つのメニューにまとまります。たとえば video の 2 つのプラグインのコマンドは、どちらも **Widgets › Video** に並びます。

**Animated** と **Video** のような、拡張機能のコマンドが加わるメニューの順番は、[Plugin Manager Panel](panel-plugin-manager.md#order) の **Order** Tab の **Command Order** で変更できます。Wafer に最初から入っている、組み込みのコマンドは、いつも拡張機能のコマンドより上に並びます。

## この種類のプラグイン {#plugins data-alias="Animated Mapping Video Zip Selection 組み込み"}

名前は、コマンドが加わるメニューの場所を表します。括弧の中の Grid は GridViewer Panel、Viewer は FileViewer Panel のことです。

| 名前 | 拡張機能 | 初期設定 | 概要 |
|---|---|---|---|
| [Widgets › Animated](commands-widgets-animated.md) | [animated](extension-animated.md) | オン | アニメーション画像の表示のしかたと、キャッシュの上限の設定 |
| [Widgets › Mapping](commands-widgets-mapping.md) | [mapping](extension-mapping.md) | オン | Mapping Panel でのファイルの選択と、表示のしかたの変更 |
| [Widgets › Video (Grid)](extension-video.md#command-widgets-video-grid) | [video](extension-video.md) | オン | GridViewer Panel の動画の音量・自動で再生する条件・同時に再生する数の設定 |
| [Widgets › Video (Viewer)](extension-video.md#command-widgets-video-viewer) | [video](extension-video.md) | オン | FileViewer Panel での動画の再生の操作 |
| [Widgets › Zip](commands-widgets-zip.md) | [zip](extension-zip.md) | オン | ZIP ファイルの中身を表示するときのキャッシュの上限の設定 |
| [Selection](commands-selection.md) | [mapping](extension-mapping.md) | オン | 選択したファイルを Mapping Panel に追加する操作と、Mapping Panel から外す操作（**Selection › Mapping** に加わる） |

※ 表に無いコマンドは、組み込みの CommandPlugin のもので、オフにできません。そのうち、拡張機能が増やしたパネルを表示するコマンドと、拡張機能が増やした GridViewer Panel のレイアウトに切り替えるコマンドは、その拡張機能を使っているときだけメニューに並びます。
