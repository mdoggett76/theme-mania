namespace ThemeMania.Builder;

/// <summary>
/// The languages a Notepad++ theme colours, and the role each of their styles has. The structure (style names, style
/// numbers, keyword classes) follows Notepad++'s own stylers.model.xml and DarkModeDefault.xml (read 29 Dec 2026).
/// Languages not listed here keep Notepad++'s own colours.
/// </summary>
public sealed partial class NotepadTheme
{
    /// <param name="Styles">"STYLE NAME:style number[:keyword class];..."</param>
    private sealed record Language(string Name, string Description, string Styles);

    private static readonly Language[] Languages =
    [
        new("bash", "Shell",
            "DEFAULT:0;ERROR:1;INSTRUCTION WORD:4:instre1;NUMBER:3;STRING:5;CHARACTER:6;OPERATOR:7;IDENTIFIER:8;"
            + "SCALAR:9;COMMENT LINE:2;PARAM:10;BACKTICKS:11;HERE DELIM:12;HERE Q:13;USER KEYWORDS 1:128:substyle1;"
            + "USER KEYWORDS 2:129:substyle2;USER KEYWORDS 3:130:substyle3;USER KEYWORDS 4:131:substyle4;"
            + "USER SCALAR 1:132:substyle5;USER SCALAR 2:133:substyle6;USER SCALAR 3:134:substyle7;"
            + "USER SCALAR 4:135:substyle8"),
        new("batch", "Batch",
            "DEFAULT:0;COMMENT:1;KEYWORDS:2:instre1;LABEL:3;HIDE SYMBOL:4;COMMAND:5;VARIABLE:6;OPERATOR:7;"
            + "AFTER LABEL:8"),
        new("c", "C",
            "PREPROCESSOR:9;DEFAULT:11;INSTRUCTION WORD:5:instre1;TYPE WORD:16:type1;NUMBER:4;STRING:6;"
            + "CHARACTER:7;OPERATOR:10;VERBATIM:13;REGEX:14;COMMENT:1;COMMENT LINE:2;COMMENT DOC:3;"
            + "COMMENT LINE DOC:15;COMMENT DOC KEYWORD:17;COMMENT DOC KEYWORD ERROR:18;PREPROCESSOR COMMENT:23;"
            + "PREPROCESSOR COMMENT DOC:24;USER KEYWORDS 1:128:substyle1;USER KEYWORDS 2:129:substyle2;"
            + "USER KEYWORDS 3:130:substyle3;USER KEYWORDS 4:131:substyle4;USER KEYWORDS 5:132:substyle5;"
            + "USER KEYWORDS 6:133:substyle6;USER KEYWORDS 7:134:substyle7;USER KEYWORDS 8:135:substyle8"),
        new("cpp", "C++",
            "PREPROCESSOR:9;DEFAULT:11;INSTRUCTION WORD:5:instre1;TYPE WORD:16:type1;NUMBER:4;STRING:6;"
            + "CHARACTER:7;OPERATOR:10;VERBATIM:13;REGEX:14;COMMENT:1;COMMENT LINE:2;COMMENT DOC:3;"
            + "COMMENT LINE DOC:15;COMMENT DOC KEYWORD:17;COMMENT DOC KEYWORD ERROR:18;PREPROCESSOR COMMENT:23;"
            + "PREPROCESSOR COMMENT DOC:24;USER KEYWORDS 1:128:substyle1;USER KEYWORDS 2:129:substyle2;"
            + "USER KEYWORDS 3:130:substyle3;USER KEYWORDS 4:131:substyle4;USER KEYWORDS 5:132:substyle5;"
            + "USER KEYWORDS 6:133:substyle6;USER KEYWORDS 7:134:substyle7;USER KEYWORDS 8:135:substyle8;"
            + "STRINGRAW:20;USERLITERAL:25"),
        new("cs", "C#",
            "PREPROCESSOR:9;DEFAULT:11;INSTRUCTION WORD:5:instre1;TYPE WORD:16:type1;NUMBER:4;STRING:6;"
            + "CHARACTER:7;OPERATOR:10;VERBATIM:13;REGEX:14;COMMENT:1;COMMENT LINE:2;COMMENT DOC:3;"
            + "COMMENT LINE DOC:15;COMMENT DOC KEYWORD:17;COMMENT DOC KEYWORD ERROR:18;PREPROCESSOR COMMENT:23;"
            + "PREPROCESSOR COMMENT DOC:24;USER KEYWORDS 1:128:substyle1;USER KEYWORDS 2:129:substyle2;"
            + "USER KEYWORDS 3:130:substyle3;USER KEYWORDS 4:131:substyle4;USER KEYWORDS 5:132:substyle5;"
            + "USER KEYWORDS 6:133:substyle6;USER KEYWORDS 7:134:substyle7;USER KEYWORDS 8:135:substyle8"),
        new("css", "CSS",
            "DEFAULT:0;TAG:1;CLASS:2;PSEUDOCLASS:3:instre2;UNKNOWN PSEUDOCLASS:4;OPERATOR:5;IDENTIFIER:6:instre1;"
            + "UNKNOWN IDENTIFIER:7;VALUE:8;COMMENT:9;ID:10;IMPORTANT:11;DIRECTIVE:12;DOUBLE STRING:13;"
            + "SINGLE STRING:14;ATTRIBUTE:16;PSEUDOELEMENT:18:type3;LEGACY PSEUDOELEMENT:20:type5;MEDIA:22;"
            + "VARIABLE:23"),
        new("diff", "DIFF",
            "DEFAULT:0;COMMENT:1;COMMAND:2;HEADER:3;POSITION:4;DELETED:5;ADDED:6"),
        new("go", "Go",
            "PREPROCESSOR:9;DEFAULT:11;INSTRUCTION WORD:5:instre1;TYPE WORD:16:type1;NUMBER:4;STRING:6;"
            + "CHARACTER:7;OPERATOR:10;VERBATIM:13;REGEX:14;COMMENT:1;COMMENT LINE:2;COMMENT DOC:3;"
            + "COMMENT LINE DOC:15;COMMENT DOC KEYWORD:17;COMMENT DOC KEYWORD ERROR:18;PREPROCESSOR COMMENT:23;"
            + "PREPROCESSOR COMMENT DOC:24;USER KEYWORDS 1:128:substyle1;USER KEYWORDS 2:129:substyle2;"
            + "USER KEYWORDS 3:130:substyle3;USER KEYWORDS 4:131:substyle4;USER KEYWORDS 5:132:substyle5;"
            + "USER KEYWORDS 6:133:substyle6;USER KEYWORDS 7:134:substyle7;USER KEYWORDS 8:135:substyle8;"
            + "PREDECLARED IDENTIFIERS:19:instre2;STRING RAW:20"),
        new("html", "HTML",
            "DEFAULT:0;COMMENT:9;NUMBER:5;DOUBLE STRING:6;SINGLE STRING:7;TAG:1:instre1;TAG END:11;TAG UNKNOWN:2;"
            + "ATTRIBUTE:3;ATTRIBUTE UNKNOWN:4;SGML DEFAULT:21;SGML COMMAND:22:instre2;SGML 1ST PARAM:23;"
            + "SGML DOUBLESTRING:24;SGML SIMPLESTRING:25;SGML BLOCK DEFAULT:31;CDATA:17;VALUE:19;ENTITY:10;"
            + "USER TAGS1:192:substyle1;USER TAGS2:193:substyle2;USER TAGS3:194:substyle3;USER TAGS4:195:substyle4;"
            + "USER ATTRIBUTES1:196:substyle5;USER ATTRIBUTES2:197:substyle6;USER ATTRIBUTES3:198:substyle7;"
            + "USER ATTRIBUTES4:199:substyle8"),
        new("ini", "ini file",
            "DEFAULT:0;COMMENT:1;SECTION:2;ASSIGNMENT:3;DEFVAL:4;KEY:5"),
        new("java", "Java",
            "DEFAULT:11;INSTRUCTION WORD:5:instre1;TYPE WORD:16:type1;NUMBER:4;STRING:6;CHARACTER:7;OPERATOR:10;"
            + "VERBATIM:13;REGEX:14;COMMENT:1;COMMENT LINE:2;COMMENT DOC:3;COMMENT LINE DOC:15;"
            + "COMMENT DOC KEYWORD:17;COMMENT DOC KEYWORD ERROR:18;USER KEYWORDS 1:128:substyle1;"
            + "USER KEYWORDS 2:129:substyle2;USER KEYWORDS 3:130:substyle3;USER KEYWORDS 4:131:substyle4;"
            + "USER KEYWORDS 5:132:substyle5;USER KEYWORDS 6:133:substyle6;USER KEYWORDS 7:134:substyle7;"
            + "USER KEYWORDS 8:135:substyle8"),
        new("javascript", "JavaScript (embedded)",
            "DEFAULT:41;NUMBER:45;WORD:46;KEYWORD:47:instre1;DOUBLE STRING:48;SINGLE STRING:49;"
            + "TEMPLATE LIT. (CLIENT):53;TEMPLATE LIT. (SERVER):68;SYMBOLS:50;REGEX:52;COMMENT:42;COMMENT LINE:43;"
            + "COMMENT DOC:44;USER KEYWORDS 1:200:substyle1;USER KEYWORDS 2:201:substyle2;"
            + "USER KEYWORDS 3:202:substyle3;USER KEYWORDS 4:203:substyle4;USER KEYWORDS 5:204:substyle5;"
            + "USER KEYWORDS 6:205:substyle6;USER KEYWORDS 7:206:substyle7;USER KEYWORDS 8:207:substyle8"),
        new("javascript.js", "JavaScript",
            "DEFAULT:11;INSTRUCTION WORD:5:instre1;TYPE WORD:16:type1;WINDOW INSTRUCTION:19:instre2;NUMBER:4;"
            + "STRING:6;STRING RAW:20;CHARACTER:7;OPERATOR:10;VERBATIM:13;REGEX:14;COMMENT:1;COMMENT LINE:2;"
            + "COMMENT DOC:3;COMMENT LINE DOC:15;COMMENT DOC KEYWORD:17;COMMENT DOC KEYWORD ERROR:18;"
            + "USER KEYWORDS 1:128:substyle1;USER KEYWORDS 2:129:substyle2;USER KEYWORDS 3:130:substyle3;"
            + "USER KEYWORDS 4:131:substyle4;USER KEYWORDS 5:132:substyle5;USER KEYWORDS 6:133:substyle6;"
            + "USER KEYWORDS 7:134:substyle7;USER KEYWORDS 8:135:substyle8"),
        new("json", "JSON",
            "DEFAULT:0;NUMBER:1;STRING:2;STRING EOL:3;PROPERTY NAME:4;ESCAPE SEQUENCE:5;LINE COMMENT:6;"
            + "BLOCK COMMENT:7;OPERATOR:8;URI:9;COMPACT IRI:10;KEYWORD:11:instre1;LD KEYWORD:12:instre2;ERROR:13"),
        new("lua", "Lua",
            "DEFAULT:0;COMMENT:1;COMMENT LINE:2;COMMENT DOC:3;LITERAL STRING:8;PREPROCESSOR:9;"
            + "INSTRUCTION WORD:5:instre1;NUMBER:4;STRING:6;CHARACTER:7;OPERATOR:10;FUNC1:13:instre2;"
            + "FUNC2:14:type1;FUNC3:15:type2;USER KEYWORDS 1:16:type3;USER KEYWORDS 2:17:type4;"
            + "USER KEYWORDS 3:18:type5;USER KEYWORDS 4:19:type6;IDENTIFIER:11;LABEL:20;"
            + "USER KEYWORDS 5:128:substyle1;USER KEYWORDS 6:129:substyle2;USER KEYWORDS 7:130:substyle3;"
            + "USER KEYWORDS 8:131:substyle4"),
        new("makefile", "Makefile",
            "DEFAULT:0;COMMENT:1;PREPROCESSOR:2;IDENTIFIER:3;OPERATOR:4;TARGET:5;IDEOL:9"),
        new("nfo", "DOS Style",
            "DEFAULT:32"),
        new("perl", "Perl",
            "DEFAULT:0;INSTRUCTION WORD:5:instre1;NUMBER:4;OPERATOR:10;IDENTIFIER:11;SCALAR:12;ARRAY:13;HASH:14;"
            + "SYMBOL TABLE:15;PROTOTYPE:40;COMMENT LINE:2;STRING SINGLEQUOTE:7;STRING DOUBLEQUOTE:6;"
            + "STRING BACKTICKS:20;STRING Q:26;STRING QQ:27;STRING QX:28;STRING QR:29;STRING QW:30;REGEX MATCH:17;"
            + "REGEX SUBSTITUTION:18;TRANSLATION:44;HEREDOC DELIMITER:22;HEREDOC SINGLEQUOTE:23;"
            + "HEREDOC DOUBLEQUOTE:24;HEREDOC BACKTICK:25;VAR IN STRING:43;VAR IN REGEX:54;"
            + "VAR IN REGEX SUBSTITUTION:55;VAR IN BACKTICKS:57;VAR IN HEREDOC DOUBLEQUOTE:61;"
            + "VAR IN HEREDOC BACKTICK:62;VAR IN STRING QQ:64;VAR IN STRING QX:65;VAR IN STRING QR:66;"
            + "FORMAT IDENTIFIER:41;FORMAT BODY:42;DATA SECTION:21;POD:3;POD VERBATIM:31;ERROR:1"),
        new("php", "php",
            "QUESTION MARK:18;DEFAULT:118;STRING:119;COMPLEX VARIABLE:104;STRING VARIABLE:126;SIMPLE STRING:120;"
            + "KEYWORDS:121:instre1;NUMBER:122;VARIABLE:123;COMMENT:124;COMMENT LINE:125;OPERATOR:127;"
            + "PREDEFINED:213:substyle6;FUNCS AND METHODS 1:214:substyle7;FUNCS AND METHODS 2:215:substyle8;"
            + "USER KEYWORDS 1:208:substyle1;USER KEYWORDS 2:209:substyle2;USER KEYWORDS 3:210:substyle3;"
            + "USER KEYWORDS 4:211:substyle4;USER KEYWORDS 5:212:substyle5"),
        new("powershell", "PowerShell",
            "DEFAULT:0;COMMENT:1;STRING:2;CHARACTER:3;NUMBER:4;VARIABLE:5;OPERATOR:6;IDENTIFIER:7;"
            + "INSTRUCTION WORD:8:instre1;CMDLET:9:instre2;ALIAS:10:type1;FUNCTION:11:type2;USER KEYWORDS:12:type3;"
            + "COMMENT STREAM:13;HERE STRING:14;HERE CHARACTER:15;COMMENT DOC KEYWORD:16:type4"),
        new("props", "Properties file",
            "DEFAULT:0;COMMENT:1;SECTION:2;ASSIGNMENT:3;DEFVAL:4;KEY:5"),
        new("python", "Python",
            "DEFAULT:0;COMMENT LINE:1;NUMBER:2;STRING:3;CHARACTER:4;KEYWORDS:5:instre1;TRIPLE:6;TRIPLE DOUBLE:7;"
            + "CLASS NAME:8;DEF NAME:9;OPERATOR:10;IDENTIFIER:11;COMMENT BLOCK:12;BUILTINS:14:instre2;DECORATOR:15;"
            + "ATTRIBUTE:20;F STRING:16;F CHARACTER:17;F TRIPLE:18;F TRIPLEDOUBLE:19;USER KEYWORDS 1:128:substyle1;"
            + "USER KEYWORDS 2:129:substyle2;USER KEYWORDS 3:130:substyle3;USER KEYWORDS 4:131:substyle4;"
            + "USER KEYWORDS 5:132:substyle5;USER KEYWORDS 6:133:substyle6;USER KEYWORDS 7:134:substyle7;"
            + "USER KEYWORDS 8:135:substyle8"),
        new("ruby", "Ruby",
            "DEFAULT:0;ERROR:1;COMMENT LINE:2;POD:3;NUMBER:4;INSTRUCTION:5:instre1;STRING:6;CHARACTER:7;"
            + "CLASS NAME:8;DEF NAME:9;OPERATOR:10;IDENTIFIER:11;REGEX:12;GLOBAL:13;SYMBOL:14;MODULE NAME:15;"
            + "INSTANCE VAR:16;CLASS VAR:17;BACKTICKS:18;DATA SECTION:19;STRING Q:24"),
        new("rust", "Rust",
            "DEFAULT:32;WHITESPACE:0;BLOCK COMMENT:1;LINE COMMENT:2;BLOCK DOC COMMENT:3;LINE DOC COMMENT:4;"
            + "NUMBER:5;KEYWORDS 1:6:instre1;KEYWORDS 2:7:instre2;KEYWORDS 3:8:type1;KEYWORDS 4:9:type2;"
            + "KEYWORDS 5:10:type3;KEYWORDS 6:11:type4;KEYWORDS 7:12:type5;REGULAR STRING:13;RAW STRING:14;"
            + "CHARACTER:15;OPERATOR:16;IDENTIFIER:17;LIFETIME:18;MACRO:19;LEXICAL ERROR:20;BYTE STRING:21;"
            + "RAW BYTE STRING:22;BYTE CHARACTER:23;C STRING:24;RAW C STRING:25"),
        new("sql", "SQL",
            "KEYWORD:5:instre1;USER1:16:instre2;KEYWORD2:19:type3;NUMBER:4;STRING:6;STRING2:7;OPERATOR:10;"
            + "COMMENT:1;COMMENT LINE:2;COMMENT DOC:3;Q OPERATOR:24"),
        new("typescript", "TypeScript",
            "DEFAULT:11;INSTRUCTION WORD:5:instre1;TYPE WORD:16:type1;WINDOW INSTRUCTION:19:;NUMBER:4;STRING:6;"
            + "STRING RAW:20;CHARACTER:7;OPERATOR:10;VERBATIM:13;REGEX:14;COMMENT:1;COMMENT LINE:2;COMMENT DOC:3;"
            + "COMMENT LINE DOC:15;COMMENT DOC KEYWORD:17;COMMENT DOC KEYWORD ERROR:18;"
            + "USER KEYWORDS 1:128:substyle1;USER KEYWORDS 2:129:substyle2;USER KEYWORDS 3:130:substyle3;"
            + "USER KEYWORDS 4:131:substyle4;USER KEYWORDS 5:132:substyle5;USER KEYWORDS 6:133:substyle6;"
            + "USER KEYWORDS 7:134:substyle7;USER KEYWORDS 8:135:substyle8"),
        new("vb", "VB / VBS",
            "DEFAULT:7;COMMENT:1;NUMBER:2;WORD:3:instre1;STRING:4;PREPROCESSOR:5;OPERATOR:6;DATE:8"),
        new("xml", "XML",
            "XML START:12;XML END:13;DEFAULT:0;COMMENT:9;NUMBER:5;DOUBLE STRING:6;SINGLE STRING:7;TAG:1;"
            + "TAG END:11;TAG UNKNOWN:2;ATTRIBUTE:3;ATTRIBUTE UNKNOWN:4;SGML DEFAULT:21;SGML COMMAND:22:instre1;"
            + "SGML 1ST PARAM:23;SGML DOUBLESTRING:24;SGML SIMPLESTRING:25;SGML BLOCK DEFAULT:31;CDATA:17;"
            + "ENTITY:10;USER ATTRIBUTES 1:192:substyle1;USER ATTRIBUTES 2:193:substyle2;"
            + "USER ATTRIBUTES 3:194:substyle3;USER ATTRIBUTES 4:195:substyle4;USER ATTRIBUTES 5:196:substyle5;"
            + "USER ATTRIBUTES 6:197:substyle6;USER ATTRIBUTES 7:198:substyle7;USER ATTRIBUTES 8:199:substyle8"),
        new("yaml", "YAML",
            "DEFAULT:0;IDENTIFIER:2;COMMENT:1;INSTRUCTION WORD:3:instre1;NUMBER:4;REFERENCE:5;DOCUMENT:6;TEXT:7;"
            + "ERROR:8"),
    ];

    /// <summary>A style's role in one language, where its name alone would say something else.</summary>
    private static readonly Dictionary<string, Dictionary<string, string>> Own = new()
    {
        ["css"] = new()
        {
            ["TAG"] = "tag", ["CLASS"] = "type", ["ID"] = "function", ["PSEUDOCLASS"] = "constant",
            ["PSEUDOELEMENT"] = "constant", ["LEGACY PSEUDOELEMENT"] = "constant",
            ["UNKNOWN PSEUDOCLASS"] = "invalid", ["IDENTIFIER"] = "attribute", ["UNKNOWN IDENTIFIER"] = "attribute",
            ["VALUE"] = "string", ["IMPORTANT"] = "escape", ["DIRECTIVE"] = "keyword", ["MEDIA"] = "keyword",
            ["VARIABLE"] = "constant", ["ATTRIBUTE"] = "attribute"
        },
        ["ini"] = new()
        {
            ["SECTION"] = "keyword", ["ASSIGNMENT"] = "punctuation", ["DEFVAL"] = "string", ["KEY"] = "attribute"
        },
        ["diff"] = new()
        {
            ["COMMAND"] = "function", ["HEADER"] = "keyword", ["POSITION"] = "changed", ["DELETED"] = "removed",
            ["ADDED"] = "added"
        },
        ["json"] = new()
        {
            ["PROPERTY NAME"] = "attribute", ["KEYWORD"] = "constant", ["LD KEYWORD"] = "type", ["URI"] = "link",
            ["COMPACT IRI"] = "link", ["STRING EOL"] = "invalid"
        },
        ["yaml"] = new()
        {
            ["IDENTIFIER"] = "attribute", ["TEXT"] = "string", ["DOCUMENT"] = "constant", ["REFERENCE"] = "type"
        },
        ["batch"] = new()
        {
            ["KEYWORDS"] = "keyword", ["COMMAND"] = "function", ["LABEL"] = "constant",
            ["HIDE SYMBOL"] = "punctuation", ["AFTER LABEL"] = "comment", ["VARIABLE"] = "attribute"
        },
        ["makefile"] = new()
        {
            ["TARGET"] = "function", ["IDENTIFIER"] = "attribute", ["IDEOL"] = "invalid"
        },
        ["javascript"] = new()
        {
            ["WORD"] = "text", ["KEYWORD"] = "keyword"
        },
        ["vb"] = new()
        {
            ["WORD"] = "keyword"
        },
        ["sql"] = new()
        {
            ["USER1"] = "type", ["KEYWORD2"] = "function", ["Q OPERATOR"] = "string"
        },
        ["html"] = new()
        {
            ["VALUE"] = "string"
        },
        ["rust"] = new()
        {
            ["KEYWORDS 1"] = "keyword", ["KEYWORDS 2"] = "type", ["KEYWORDS 3"] = "constant", ["WHITESPACE"] = "text"
        },
        ["bash"] = new()
        {
            ["HERE DELIM"] = "escape"
        },
        ["perl"] = new()
        {
            ["PROTOTYPE"] = "type", ["FORMAT IDENTIFIER"] = "function", ["FORMAT BODY"] = "string",
            ["HEREDOC DELIMITER"] = "escape", ["DATA SECTION"] = "comment", ["SYMBOL TABLE"] = "attribute"
        },
        ["ruby"] = new()
        {
            ["DATA SECTION"] = "comment", ["SYMBOL"] = "constant"
        },
        ["python"] = new()
        {
            ["ATTRIBUTE"] = "attribute"
        },
        ["props"] = new()
        {
            ["SECTION"] = "keyword", ["ASSIGNMENT"] = "punctuation", ["DEFVAL"] = "string", ["KEY"] = "attribute"
        },
    };

    /// <summary>A style's role from what its name says: the first match wins.</summary>
    private static readonly (string[] Words, string Role)[] ByName =
    [
        (["ERROR"], "invalid"),
        (["COMMENT DOC KEYWORD"], "doc"),
        (["COMMENT", "POD"], "comment"),
        (["VAR IN", "REGEX", "ESCAPE", "TRANSLATION", "ENTITY"], "escape"),
        (["STRING", "CHARACTER", "TRIPLE", "HERE ", "HEREDOC", "BACKTICKS", "VERBATIM", "TEMPLATE LIT", "USERLITERAL"], "string"),
        (["NUMBER", "DATE"], "number"),
        (["USER"], "constant"),
        (["TYPE WORD", "CLASS NAME", "MODULE NAME", "BUILTINS", "PREDECLARED", "WINDOW INSTRUCTION", "CMDLET", "PREDEFINED", "KEYWORDS 4", "KEYWORDS 5", "KEYWORDS 6", "KEYWORDS 7"], "type"),
        (["DEF NAME", "FUNC", "COMMAND", "MACRO", "ALIAS"], "function"),
        (["INSTRUCTION", "KEYWORD"], "keyword"),
        (["PREPROCESSOR", "DECORATOR", "QUESTION MARK", "XML START", "XML END", "SGML", "CDATA", "LABEL"], "constant"),
        (["VARIABLE", "SCALAR", "ARRAY", "HASH", "GLOBAL", "INSTANCE VAR", "CLASS VAR", "PARAM", "LIFETIME"], "attribute"),
        (["ATTRIBUTE"], "attribute"),
        (["TAG"], "tag"),
        (["OPERATOR", "SYMBOLS"], "punctuation"),
    ];

    private static string RoleOf(string language, string style) =>
        Own.TryGetValue(language, out var own) && own.TryGetValue(style, out var role) ? role
        : ByName.FirstOrDefault(rule => rule.Words.Any(style.Contains)).Role ?? "text";
}
