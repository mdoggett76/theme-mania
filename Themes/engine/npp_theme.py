"""Notepad++ theme in the active theme's colours.

  python -I engine/npp_theme.py  ->  build/<theme>/notepadpp/
      Theme Mania <Name>.xml    the theme: global styles + the main languages (goes in %APPDATA%\\Notepad++\\themes)
      npp.json                  facts for Setup-Theme.ps1: the file name and Notepad++'s dark-mode window colours

The structure (style names, style numbers, keyword classes) follows Notepad++'s own stylers.model.xml and
DarkModeDefault.xml (read 29 Dec 2026). Languages not listed here keep Notepad++'s own colours.
Code colours come from engine/app_colors.py.
"""
import json
import os
import shutil
import sys
from xml.sax.saxutils import quoteattr

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from palette import (BG_0, BG_1, BG_2, BG_3, BG_4, LINE, LINE_DIM, TEXT, TEXT_2, TEXT_DISABLED, UI_TEXT, WARN,  # noqa: E402
                     contrast)
import theme  # noqa: E402
import app_colors as A  # noqa: E402

OUT = theme.build("notepadpp")
FILE = f"Theme Mania {theme.NAME}.xml"
S = A.SYNTAX
BG = A.EDITOR_BG
FONT = "Consolas"


def user(first, count, name="USER KEYWORDS", cls="substyle", cls_first=1, n_first=1):
    return ";".join(f"{name} {n_first + i}:{first + i}:{cls}{cls_first + i}" for i in range(count))


C = ("PREPROCESSOR:9;DEFAULT:11;INSTRUCTION WORD:5:instre1;TYPE WORD:16:type1;NUMBER:4;STRING:6;CHARACTER:7;OPERATOR:10;"
     "VERBATIM:13;REGEX:14;COMMENT:1;COMMENT LINE:2;COMMENT DOC:3;COMMENT LINE DOC:15;COMMENT DOC KEYWORD:17;"
     "COMMENT DOC KEYWORD ERROR:18;PREPROCESSOR COMMENT:23;PREPROCESSOR COMMENT DOC:24;" + user(128, 8))
JS = ("DEFAULT:11;INSTRUCTION WORD:5:instre1;TYPE WORD:16:type1;WINDOW INSTRUCTION:19:{w};NUMBER:4;STRING:6;STRING RAW:20;"
      "CHARACTER:7;OPERATOR:10;VERBATIM:13;REGEX:14;COMMENT:1;COMMENT LINE:2;COMMENT DOC:3;COMMENT LINE DOC:15;"
      "COMMENT DOC KEYWORD:17;COMMENT DOC KEYWORD ERROR:18;" + user(128, 8))
INI = "DEFAULT:0;COMMENT:1;SECTION:2;ASSIGNMENT:3;DEFVAL:4;KEY:5"

# language -> (description, "STYLE NAME:style number[:keyword class];...")
LEXERS = {
    "bash": ("Shell", "DEFAULT:0;ERROR:1;INSTRUCTION WORD:4:instre1;NUMBER:3;STRING:5;CHARACTER:6;OPERATOR:7;IDENTIFIER:8;"
             "SCALAR:9;COMMENT LINE:2;PARAM:10;BACKTICKS:11;HERE DELIM:12;HERE Q:13;" + user(128, 4) + ";"
             + user(132, 4, "USER SCALAR", cls_first=5)),
    "batch": ("Batch", "DEFAULT:0;COMMENT:1;KEYWORDS:2:instre1;LABEL:3;HIDE SYMBOL:4;COMMAND:5;VARIABLE:6;OPERATOR:7;"
              "AFTER LABEL:8"),
    "c": ("C", C),
    "cpp": ("C++", C + ";STRINGRAW:20;USERLITERAL:25"),
    "cs": ("C#", C),
    "css": ("CSS", "DEFAULT:0;TAG:1;CLASS:2;PSEUDOCLASS:3:instre2;UNKNOWN PSEUDOCLASS:4;OPERATOR:5;IDENTIFIER:6:instre1;"
            "UNKNOWN IDENTIFIER:7;VALUE:8;COMMENT:9;ID:10;IMPORTANT:11;DIRECTIVE:12;DOUBLE STRING:13;SINGLE STRING:14;"
            "ATTRIBUTE:16;PSEUDOELEMENT:18:type3;LEGACY PSEUDOELEMENT:20:type5;MEDIA:22;VARIABLE:23"),
    "diff": ("DIFF", "DEFAULT:0;COMMENT:1;COMMAND:2;HEADER:3;POSITION:4;DELETED:5;ADDED:6"),
    "go": ("Go", C + ";PREDECLARED IDENTIFIERS:19:instre2;STRING RAW:20"),
    "html": ("HTML", "DEFAULT:0;COMMENT:9;NUMBER:5;DOUBLE STRING:6;SINGLE STRING:7;TAG:1:instre1;TAG END:11;TAG UNKNOWN:2;"
             "ATTRIBUTE:3;ATTRIBUTE UNKNOWN:4;SGML DEFAULT:21;SGML COMMAND:22:instre2;SGML 1ST PARAM:23;"
             "SGML DOUBLESTRING:24;SGML SIMPLESTRING:25;SGML BLOCK DEFAULT:31;CDATA:17;VALUE:19;ENTITY:10;"
             + ";".join(f"USER TAGS{i + 1}:{192 + i}:substyle{i + 1}" for i in range(4)) + ";"
             + ";".join(f"USER ATTRIBUTES{i + 1}:{196 + i}:substyle{i + 5}" for i in range(4))),
    "ini": ("ini file", INI),
    "java": ("Java", C.replace("PREPROCESSOR:9;", "").replace("PREPROCESSOR COMMENT:23;PREPROCESSOR COMMENT DOC:24;", "")),
    "javascript": ("JavaScript (embedded)", "DEFAULT:41;NUMBER:45;WORD:46;KEYWORD:47:instre1;DOUBLE STRING:48;"
                   "SINGLE STRING:49;TEMPLATE LIT. (CLIENT):53;TEMPLATE LIT. (SERVER):68;SYMBOLS:50;REGEX:52;COMMENT:42;"
                   "COMMENT LINE:43;COMMENT DOC:44;" + user(200, 8)),
    "javascript.js": ("JavaScript", JS.format(w="instre2")),
    "json": ("JSON", "DEFAULT:0;NUMBER:1;STRING:2;STRING EOL:3;PROPERTY NAME:4;ESCAPE SEQUENCE:5;LINE COMMENT:6;"
             "BLOCK COMMENT:7;OPERATOR:8;URI:9;COMPACT IRI:10;KEYWORD:11:instre1;LD KEYWORD:12:instre2;ERROR:13"),
    "lua": ("Lua", "DEFAULT:0;COMMENT:1;COMMENT LINE:2;COMMENT DOC:3;LITERAL STRING:8;PREPROCESSOR:9;"
            "INSTRUCTION WORD:5:instre1;NUMBER:4;STRING:6;CHARACTER:7;OPERATOR:10;FUNC1:13:instre2;FUNC2:14:type1;"
            "FUNC3:15:type2;" + user(16, 4, cls="type", cls_first=3) + ";IDENTIFIER:11;LABEL:20;"
            + user(128, 4, n_first=5)),
    "makefile": ("Makefile", "DEFAULT:0;COMMENT:1;PREPROCESSOR:2;IDENTIFIER:3;OPERATOR:4;TARGET:5;IDEOL:9"),
    "nfo": ("DOS Style", "DEFAULT:32"),
    "perl": ("Perl", "DEFAULT:0;INSTRUCTION WORD:5:instre1;NUMBER:4;OPERATOR:10;IDENTIFIER:11;SCALAR:12;ARRAY:13;HASH:14;"
             "SYMBOL TABLE:15;PROTOTYPE:40;COMMENT LINE:2;STRING SINGLEQUOTE:7;STRING DOUBLEQUOTE:6;STRING BACKTICKS:20;"
             "STRING Q:26;STRING QQ:27;STRING QX:28;STRING QR:29;STRING QW:30;REGEX MATCH:17;REGEX SUBSTITUTION:18;"
             "TRANSLATION:44;HEREDOC DELIMITER:22;HEREDOC SINGLEQUOTE:23;HEREDOC DOUBLEQUOTE:24;HEREDOC BACKTICK:25;"
             "VAR IN STRING:43;VAR IN REGEX:54;VAR IN REGEX SUBSTITUTION:55;VAR IN BACKTICKS:57;"
             "VAR IN HEREDOC DOUBLEQUOTE:61;VAR IN HEREDOC BACKTICK:62;VAR IN STRING QQ:64;VAR IN STRING QX:65;"
             "VAR IN STRING QR:66;FORMAT IDENTIFIER:41;FORMAT BODY:42;DATA SECTION:21;POD:3;POD VERBATIM:31;ERROR:1"),
    "php": ("php", "QUESTION MARK:18;DEFAULT:118;STRING:119;COMPLEX VARIABLE:104;STRING VARIABLE:126;SIMPLE STRING:120;"
            "KEYWORDS:121:instre1;NUMBER:122;VARIABLE:123;COMMENT:124;COMMENT LINE:125;OPERATOR:127;"
            "PREDEFINED:213:substyle6;FUNCS AND METHODS 1:214:substyle7;FUNCS AND METHODS 2:215:substyle8;" + user(208, 5)),
    "powershell": ("PowerShell", "DEFAULT:0;COMMENT:1;STRING:2;CHARACTER:3;NUMBER:4;VARIABLE:5;OPERATOR:6;IDENTIFIER:7;"
                   "INSTRUCTION WORD:8:instre1;CMDLET:9:instre2;ALIAS:10:type1;FUNCTION:11:type2;USER KEYWORDS:12:type3;"
                   "COMMENT STREAM:13;HERE STRING:14;HERE CHARACTER:15;COMMENT DOC KEYWORD:16:type4"),
    "props": ("Properties file", INI),
    "python": ("Python", "DEFAULT:0;COMMENT LINE:1;NUMBER:2;STRING:3;CHARACTER:4;KEYWORDS:5:instre1;TRIPLE:6;"
               "TRIPLE DOUBLE:7;CLASS NAME:8;DEF NAME:9;OPERATOR:10;IDENTIFIER:11;COMMENT BLOCK:12;BUILTINS:14:instre2;"
               "DECORATOR:15;ATTRIBUTE:20;F STRING:16;F CHARACTER:17;F TRIPLE:18;F TRIPLEDOUBLE:19;" + user(128, 8)),
    "ruby": ("Ruby", "DEFAULT:0;ERROR:1;COMMENT LINE:2;POD:3;NUMBER:4;INSTRUCTION:5:instre1;STRING:6;CHARACTER:7;"
             "CLASS NAME:8;DEF NAME:9;OPERATOR:10;IDENTIFIER:11;REGEX:12;GLOBAL:13;SYMBOL:14;MODULE NAME:15;"
             "INSTANCE VAR:16;CLASS VAR:17;BACKTICKS:18;DATA SECTION:19;STRING Q:24"),
    "rust": ("Rust", "DEFAULT:32;WHITESPACE:0;BLOCK COMMENT:1;LINE COMMENT:2;BLOCK DOC COMMENT:3;LINE DOC COMMENT:4;NUMBER:5;"
             + ";".join(f"KEYWORDS {i + 1}:{6 + i}:{c}" for i, c in
                        enumerate(("instre1", "instre2", "type1", "type2", "type3", "type4", "type5")))
             + ";REGULAR STRING:13;RAW STRING:14;CHARACTER:15;OPERATOR:16;IDENTIFIER:17;LIFETIME:18;MACRO:19;"
             "LEXICAL ERROR:20;BYTE STRING:21;RAW BYTE STRING:22;BYTE CHARACTER:23;C STRING:24;RAW C STRING:25"),
    "sql": ("SQL", "KEYWORD:5:instre1;USER1:16:instre2;KEYWORD2:19:type3;NUMBER:4;STRING:6;STRING2:7;OPERATOR:10;"
            "COMMENT:1;COMMENT LINE:2;COMMENT DOC:3;Q OPERATOR:24"),
    "typescript": ("TypeScript", JS.format(w="")),
    "vb": ("VB / VBS", "DEFAULT:7;COMMENT:1;NUMBER:2;WORD:3:instre1;STRING:4;PREPROCESSOR:5;OPERATOR:6;DATE:8"),
    "xml": ("XML", "XML START:12;XML END:13;DEFAULT:0;COMMENT:9;NUMBER:5;DOUBLE STRING:6;SINGLE STRING:7;TAG:1;TAG END:11;"
            "TAG UNKNOWN:2;ATTRIBUTE:3;ATTRIBUTE UNKNOWN:4;SGML DEFAULT:21;SGML COMMAND:22:instre1;SGML 1ST PARAM:23;"
            "SGML DOUBLESTRING:24;SGML SIMPLESTRING:25;SGML BLOCK DEFAULT:31;CDATA:17;ENTITY:10;"
            + user(192, 8, "USER ATTRIBUTES")),
    "yaml": ("YAML", "DEFAULT:0;IDENTIFIER:2;COMMENT:1;INSTRUCTION WORD:3:instre1;NUMBER:4;REFERENCE:5;DOCUMENT:6;TEXT:7;"
             "ERROR:8"),
}

# a style's role, by language first, then by what its name says (first match wins)
OWN = {
    "css": {"TAG": "tag", "CLASS": "type", "ID": "function", "PSEUDOCLASS": "constant", "PSEUDOELEMENT": "constant",
            "LEGACY PSEUDOELEMENT": "constant", "UNKNOWN PSEUDOCLASS": "invalid", "IDENTIFIER": "attribute",
            "UNKNOWN IDENTIFIER": "attribute", "VALUE": "string", "IMPORTANT": "escape", "DIRECTIVE": "keyword",
            "MEDIA": "keyword", "VARIABLE": "constant", "ATTRIBUTE": "attribute"},
    "ini": {"SECTION": "keyword", "ASSIGNMENT": "punctuation", "DEFVAL": "string", "KEY": "attribute"},
    "diff": {"COMMAND": "function", "HEADER": "keyword", "POSITION": "changed", "DELETED": "removed", "ADDED": "added"},
    "json": {"PROPERTY NAME": "attribute", "KEYWORD": "constant", "LD KEYWORD": "type", "URI": "link",
             "COMPACT IRI": "link", "STRING EOL": "invalid"},
    "yaml": {"IDENTIFIER": "attribute", "TEXT": "string", "DOCUMENT": "constant", "REFERENCE": "type"},
    "batch": {"KEYWORDS": "keyword", "COMMAND": "function", "LABEL": "constant", "HIDE SYMBOL": "punctuation",
              "AFTER LABEL": "comment", "VARIABLE": "attribute"},
    "makefile": {"TARGET": "function", "IDENTIFIER": "attribute", "IDEOL": "invalid"},
    "javascript": {"WORD": "text", "KEYWORD": "keyword"},
    "vb": {"WORD": "keyword"},
    "sql": {"USER1": "type", "KEYWORD2": "function", "Q OPERATOR": "string"},
    "html": {"VALUE": "string"},
    "rust": {"KEYWORDS 1": "keyword", "KEYWORDS 2": "type", "KEYWORDS 3": "constant", "WHITESPACE": "text"},
    "bash": {"HERE DELIM": "escape"},
    "perl": {"PROTOTYPE": "type", "FORMAT IDENTIFIER": "function", "FORMAT BODY": "string", "HEREDOC DELIMITER": "escape",
             "DATA SECTION": "comment", "SYMBOL TABLE": "attribute"},
    "ruby": {"DATA SECTION": "comment", "SYMBOL": "constant"},
    "python": {"ATTRIBUTE": "attribute"},
}
OWN["props"] = OWN["ini"]
BY_NAME = [
    (("ERROR",), "invalid"),
    (("COMMENT DOC KEYWORD",), "doc"),
    (("COMMENT", "POD"), "comment"),
    (("VAR IN", "REGEX", "ESCAPE", "TRANSLATION", "ENTITY"), "escape"),
    (("STRING", "CHARACTER", "TRIPLE", "HERE ", "HEREDOC", "BACKTICKS", "VERBATIM", "TEMPLATE LIT", "USERLITERAL"), "string"),
    (("NUMBER", "DATE"), "number"),
    (("USER",), "constant"),
    (("TYPE WORD", "CLASS NAME", "MODULE NAME", "BUILTINS", "PREDECLARED", "WINDOW INSTRUCTION", "CMDLET",
      "PREDEFINED", "KEYWORDS 4", "KEYWORDS 5", "KEYWORDS 6", "KEYWORDS 7"), "type"),
    (("DEF NAME", "FUNC", "COMMAND", "MACRO", "ALIAS"), "function"),
    (("INSTRUCTION", "KEYWORD"), "keyword"),
    (("PREPROCESSOR", "DECORATOR", "QUESTION MARK", "XML START", "XML END", "SGML", "CDATA", "LABEL"), "constant"),
    (("VARIABLE", "SCALAR", "ARRAY", "HASH", "GLOBAL", "INSTANCE VAR", "CLASS VAR", "PARAM", "LIFETIME"), "attribute"),
    (("ATTRIBUTE",), "attribute"),
    (("TAG",), "tag"),
    (("OPERATOR", "SYMBOLS"), "punctuation"),
]
BOLD, ITALIC = 1, 2
STYLE = {"keyword": BOLD, "comment": ITALIC, "doc": ITALIC | BOLD, "tag": 0}


def role(lexer, name):
    if name in OWN.get(lexer, {}):
        return OWN[lexer][name]
    for words, r in BY_NAME:
        if any(w in name for w in words):
            return r
    return "text"


def colour(r):
    if r == "doc":
        return S["type"]
    if r == "link":
        return A.LINK
    return S[r]


def hx(c):
    return "%02X%02X%02X" % tuple(c[:3])


def dark(c, t=0.62):
    """A dark tint of an accent, for marks behind text (text must still read on it)."""
    out = A.mix(c, BG, t)
    while contrast(S["text"], out) < 4.5 and t < 0.95:
        t += 0.03
        out = A.mix(c, BG, t)
    return out


def global_styles():
    dim = A.lift(A.mix(TEXT_2, BG_1, 0.3), BG_1, 3.5)
    marks = [A.X.get(k, WARN) for k in ("cyan", "yellow", "red", "purple", "green")]
    g = [
        ("Default Style", 32, S["text"], BG, 0, FONT, "10"),
        ("Indent guideline style", 37, LINE_DIM, BG, 0),
        ("Brace highlight style", 34, A.lift(A.ACCENT, BG_3, 4.5), BG_3, BOLD),
        ("Bad brace colour", 35, S["invalid"], BG, BOLD),
        ("Current line background colour", 0, S["text"], A.LINE_BG, 0),
        ("Selected text colour", 0, TEXT, A.SELECTION, 0),
        ("Multi-selected text color", 0, TEXT, A.mix(A.SELECTION, BG_4, 0.35), 0),
        ("Caret colour", 2069, A.ACCENT, BG, 0),
        ("Multi-edit carets color", 0, A.ACCENT, BG, 0),
        ("Edge colour", 0, LINE_DIM, BG, 0),
        ("Line number margin", 33, dim, BG_1, 0),
        ("Bookmark margin", 0, dim, BG_1, 0),
        ("Change History margin", 0, dim, BG_1, 0),
        ("Change History modified", 0, S["changed"], S["changed"], 0),
        ("Change History revert modified", 0, A.mix(S["added"], S["changed"], 0.5), A.mix(S["added"], S["changed"], 0.5), 0),
        ("Change History revert origin", 0, S["function"], S["function"], 0),
        ("Change History saved", 0, S["added"], S["added"], 0),
        ("Fold", 0, dim, BG_1, 0),
        ("Fold active", 0, A.ACCENT, BG_1, 0),
        ("Fold margin", 0, BG_1, BG_1, 0),
        ("White space symbol", 0, LINE, BG, 0),
        ("Smart Highlighting", 29, S["text"], BG_4, 0),
        ("Find Mark Style", 31, S["text"], dark(WARN, 0.5), 0),
        ("Find status: Not found", 0, S["invalid"], BG, 0),
        ("Find status: Message", 0, A.lift(A.ACCENT, BG_1, 4.5), BG, 0),
        ("Find status: Search end reached", 0, S["added"], BG, 0),
    ]
    g += [(f"Mark Style {i + 1}", 25 - i, S["text"], dark(c), 0) for i, c in enumerate(marks)]
    g += [
        ("Find matches highlight all", 28, S["text"], dark(WARN, 0.6), 0),
        ("Tags match highlighting", 27, S["text"], dark(S["constant"], 0.6), 0),
        ("Tags attribute", 26, S["text"], dark(S["attribute"], 0.7), 0),
        ("Active tab focused indicator", 0, A.ACCENT, BG, 0),
        ("Active tab unfocused indicator", 0, LINE, BG, 0),
        ("Active tab text", 0, TEXT, BG, 0),
        ("Inactive tabs", 0, A.lift(TEXT_2, BG_1, 4.5), BG_1, 0),
    ]
    g += [(f"Tab color {i + 1}", 0, S["text"], dark(c, 0.45), 0) for i, c in enumerate(marks)]
    g += [(f"Tab color dark mode {i + 1}", 0, S["text"], dark(c, 0.55), 0) for i, c in enumerate(marks)]
    g += [
        ("URL hovered", 0, A.LINK, BG, 0),
        ("Document map", 0, BG_4, BG, 0),
        ("EOL custom color", 0, LINE, BG, 0),
        ("Non-printing characters custom color", 0, LINE, BG, 0),
        ("Global override", 0, S["text"], BG, 0),
    ]
    return g


def build_xml():
    out = ['<?xml version="1.0" encoding="UTF-8" ?>',
           f"<!-- Theme Mania: {theme.NAME}. Made by engine/npp_theme.py; change the theme's palette, not this file. -->",
           '<NotepadPlus>', '    <LexerStyles>']
    for lexer in sorted(LEXERS):
        desc, styles = LEXERS[lexer]
        out.append(f'        <LexerType name={quoteattr(lexer)} desc={quoteattr(desc)} ext="">')
        for item in styles.split(";"):
            parts = item.split(":")
            name, sid, kw = parts[0], parts[1], (parts[2] if len(parts) > 2 else "")
            r = role(lexer, name)
            line = (f'            <WordsStyle name={quoteattr(name)} styleID="{sid}" fgColor="{hx(colour(r))}" '
                    f'bgColor="{hx(BG)}" fontName="" fontStyle="{STYLE.get(r, 0)}" fontSize=""')
            if kw:
                line += f' keywordClass="{kw}"'
            out.append(line + " />")
        out.append("        </LexerType>")
    out.append('        <LexerType name="searchResult" desc="Search result" ext="">')
    for name, sid, fg, bg, st in (("Search Header", 1, A.lift(A.ACCENT, BG_3, 4.5), BG_3, BOLD),
                                  ("File Header", 2, S["function"], BG_1, BOLD),
                                  ("Line Number", 3, S["comment"], BG, 0),
                                  ("Hit Word", 4, S["number"], BG, BOLD),
                                  ("Current line background colour", 6, S["text"], A.LINE_BG, 0)):
        out.append(f'            <WordsStyle name="{name}" styleID="{sid}" fgColor="{hx(fg)}" bgColor="{hx(bg)}" '
                   f'fontName="" fontStyle="{st}" fontSize="" />')
    out += ["        </LexerType>", "    </LexerStyles>", "    <GlobalStyles>"]
    for row in global_styles():
        name, sid, fg, bg, st = row[:5]
        font, size = (row[5], row[6]) if len(row) > 5 else ("", "")
        out.append(f'        <WidgetStyle name={quoteattr(name)} styleID="{sid}" fgColor="{hx(fg)}" bgColor="{hx(bg)}" '
                   f'fontName="{font}" fontStyle="{st}" fontSize="{size}" />')
    out += ["    </GlobalStyles>", "</NotepadPlus>", ""]
    return "\r\n".join(out)


def colorref(c):
    return c[0] + 256 * c[1] + 65536 * c[2]


def dark_mode():
    """Notepad++'s own window in dark mode with a customised tone (config.xml, GUIConfig DarkMode, colorTone 32)."""
    c = dict(customColorTop=BG_2,                 # dialogs and bars
             customColorMenuHotTrack=BG_4,        # the item under the mouse
             customColorActive=BG_3,              # controls
             customColorMain=BG_1,                # the window background
             customColorError=A.mix(S["invalid"], BG_0, 0.45),
             customColorText=UI_TEXT,
             customColorDarkText=A.lift(TEXT_2, BG_2, 4.5),
             customColorDisabledText=A.lift(TEXT_DISABLED, BG_2, 2.5),
             customColorLinkText=A.lift(A.LINK, BG_2, 4.5),
             customColorEdge=LINE_DIM, customColorHotEdge=LINE, customColorDisabledEdge=A.mix(LINE_DIM, BG_1, 0.5))
    return {k: colorref(v) for k, v in c.items()}, {k: "#" + hx(v) for k, v in c.items()}


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    open(os.path.join(OUT, FILE), "w", encoding="utf-8", newline="").write(build_xml())
    ints, shown = dark_mode()
    json.dump({"name": theme.NAME, "file": FILE, "darkMode": dict(colorTone=32, **ints), "darkModeColours": shown},
              open(os.path.join(OUT, "npp.json"), "w", encoding="utf-8"), indent=2)
    n = sum(len(v[1].split(";")) for v in LEXERS.values())
    print(f"Notepad++ theme at {OUT} ({len(LEXERS) + 1} languages, {n} styles)")


if __name__ == "__main__":
    main()
