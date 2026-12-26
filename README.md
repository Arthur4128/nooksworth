# 🗄️ Nooksworth

**Nooksworth is a little chest of drawers on your Windows desktop that does what Windows doesn't, or hides.**

Click the floating **A** button, see what she found, click **Tidy up**. Don't like it? Click **Undo** and every file goes back. She speaks English and Portuguese, following your Windows language.

[Her drawers](#-her-drawers) · [Install](#-install) · [Tests](#-tests)

**Em português:** um gaveteiro para o Windows que arruma os Downloads, mostra o que enche o disco e qual programa está prendendo um arquivo, e desfaz as arrumações. Funciona sem internet e já fala português.

## 🧰 Her drawers

| Drawer | What it solves |
|---|---|
| 🧹 **Tidy up** | Downloads is a mess. She sorts it, on request or by herself. |
| 📊 **Space** | What is filling my disk? |
| 👯 **Copies** | Identical files spread over many folders. |
| 🔐 **Locked file** | "The file is in use." By **which program**? |
| 🔌 **Ports** | Who is holding port 3000, 5432 or 8080? |
| 🚪 **Startup** | What opens with Windows, and what **added itself** since the last look? |
| ☕ **Awake** | Keep the PC from sleeping during a build or download. |
| 🏷️ **Rename** | Rename many files at once, with preview and undo. |
| ⏳ **Time tunnel** | Save versions of a folder, no Git needed, and restore them to a **new** folder. |

She only shows you things and never closes a program, deletes a file or changes a Windows setting.

## ✨ What makes it different

| | |
|---|---|
| 🔒 **Private** | Works offline. No AI, no account, no internet, nothing sent anywhere. |
| 🛟 **Never deletes** | Exact copies go to a *Duplicates* folder, so you decide. |
| ↩️ **Undo** | Every tidy-up and rename is written down before it starts, even if the PC turns off halfway. |
| 👀 **Asks first** | She shows the plan before moving anything. |
| 🤖 **Automatic, if you want** | Turn it on and new files are put away every minute while she is open. |

## 🚀 Install

1. Install [Python](https://www.python.org/downloads/) 3.10 or newer.
2. On this page, click **Code → Download ZIP** and extract it to a folder you will keep.
3. In that folder, right-click an empty spot, choose **Open in Terminal** and run:

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

It only creates a shortcut on your Desktop. Open it and click the **A**. You can drag the button anywhere.

**To remove it:** click *Quit*, then delete the shortcut, the folder you extracted, and `.nooksworth` in your user folder (this last one holds the undo history).

## 📁 What goes where

Images, Videos, Audio, Documents, Spreadsheets, Archives, Installers, Others and Duplicates, all created inside Downloads.

**She leaves alone:** folders and everything inside them, shortcuts, hidden files, unfinished downloads, cloud-only files, and anything less than a minute old.

Another folder: `python -m nooksworth --folder "D:\Scans"`

## ⚠️ Good to know

- *Space*, *Copies* and *Time tunnel* skip `node_modules`, `.git`, virtual environments, AppData and cloud-only files.
- *Time tunnel* keeps its copies in `.nooksworth` in your user folder, on the same disk. It leaves out files over 100 MB. It is not a backup: if the disk fails, the versions go with it.
- *Locked file* and *Ports* may show `?` for programs run by the administrator.
- *Startup* covers the Run keys and the Startup folders, not services or scheduled tasks.

- If another program remembers the exact location of a file in Downloads, it will not find it after the move. Undo brings it back.
- Undo returns files to where they were. If a new file with the same name is there, she will not replace it and will tell you.
- If you delete or move a file yourself after a tidy-up, undo cannot bring that one back.
- Tested on Windows 11 with Python 3.12. Other versions run only in the automatic tests.

## 🧪 Tests

`python -m unittest discover -s tests -t .`

The tests work on temporary folders and never touch your files.

## 🤝 Contributing

Found a problem or missing a drawer? [Open an issue](https://github.com/Arthur4128/nooksworth/issues) with your Windows version and what you expected. If she tidied your Downloads, a star helps other people find her.

## 📄 License

MIT. Made by [Arthur4128](https://github.com/Arthur4128). The character is original.
