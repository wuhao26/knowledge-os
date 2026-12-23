"""多语言的语言表与词法参数：后缀 → 语言 → 关键字 + 注释/字符串规则。

放在 `knowledge_os.syntax` 而不是 `knowledge_os.viewers`，是因为它要有两个下游：代码文件视图，以及
Markdown 预览里的围栏代码块（`knowledge_os.parsers` 不允许依赖 viewers）。整个包只用标准库。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


def kw(text: str) -> frozenset:
    return frozenset(text.split())


@dataclass(frozen=True)
class Lang:
    """一门语言的词法参数。默认按 C 系（// 行注释、/* */ 块注释、双引号字符串）。"""

    name: str
    keywords: frozenset = field(default_factory=frozenset)
    line_comments: tuple = ("//",)
    block_open: str = "/*"
    block_close: str = "*/"
    quotes: tuple = ('"', "'")
    multiline: tuple = ()  # 可跨行的字符串定界符，如 Python 的三引号、JS 的反引号
    escape: bool = True  # 反斜杠转义
    decorator: str = ""  # 装饰器前缀，如 @
    case_insensitive: bool = False
    markup: bool = False  # <tag ...> 直接算结构
    key_value: bool = False  # 行首 `key:` / `key =` 的键着色
    types: bool = True  # 首字母大写的词当类型


PYTHON = kw(
    "and as assert async await break class continue def del elif else except False finally "
    "for from global if import in is lambda None nonlocal not or pass raise return True try "
    "while with yield match case self cls"
)
JAVA = kw(
    "abstract assert boolean break byte case catch char class const continue default do double "
    "else enum extends final finally float for goto if implements import instanceof int "
    "interface long native new package private protected public return short static strictfp "
    "super switch synchronized this throw throws transient try void volatile while var record "
    "true false null String"
)
PHP = kw(
    "abstract and array as break callable case catch class clone const continue declare default "
    "do echo else elseif empty enddeclare endfor endforeach endif endswitch endwhile extends "
    "final finally fn for foreach function global goto if implements include include_once "
    "instanceof insteadof interface isset list match namespace new or print private protected "
    "public readonly require require_once return static switch throw trait try unset use var "
    "while xor yield true false null"
)
TS = kw(
    "abstract any as assert async await bigint boolean break case catch class const constructor "
    "continue declare default delete do else enum export extends false finally for from function "
    "get if implements import in instanceof interface is keyof let module namespace never new "
    "null number object of package private protected public readonly require return set static "
    "string super switch symbol this throw true try type typeof undefined unique unknown var "
    "void while with yield"
)
ARKTS = TS | kw(
    "struct Entry Component Builder State Prop Link Provide Consume Watch ObservedObject "
    "Styles Extend BuilderParam LocalStorageStorage AppStorage PersistentStorage "
    "Column Row Text Button Image List Grid Scroll Stack Flex TextInput Tabs"
)
GO = kw(
    "break case chan const continue default defer else fallthrough for func go goto if import "
    "interface map package range return select struct switch type var nil true false iota "
    "string int int8 int16 int32 int64 uint uint8 uint16 uint32 uint64 float32 float64 "
    "complex64 complex128 byte rune bool error make new len cap append copy delete panic recover"
)
RUST = kw(
    "as async await break const continue crate dyn else enum extern false fn for if impl in let "
    "loop match mod move mut pub ref return self Self static struct super trait true type unsafe "
    "use where while yield i8 i16 i32 i64 i128 isize u8 u16 u32 u64 u128 usize f32 f64 bool char "
    "str String Vec Option Result Some None Ok Err Box"
)
C_FAMILY = kw(
    "auto break case char const continue default do double else enum extern float for goto if "
    "inline int long register restrict return short signed sizeof static struct switch typedef "
    "union unsigned void volatile while class public private protected virtual override "
    "namespace template typename using new delete this nullptr true false bool size_t"
)
CSHARP = C_FAMILY | kw(
    "abstract as base catch checked decimal delegate event finally fixed foreach implicit "
    "interface internal is lock object out params readonly ref sbyte sealed stackalloc string "
    "throw try typeof uint ulong unchecked unsafe ushort var async await get set value"
)
KOTLIN = kw(
    "as break class continue do else false for fun if in interface is null object package "
    "return super this throw true try typealias typeof val var when while by catch constructor "
    "delegate dynamic field file finally get import init param property receiver set setparam "
    "where actual abstract annotation companion const crossinline data enum expect external "
    "final infix inline inner internal lateinit noinline open operator out override private "
    "protected public reified sealed suspend tailrec vararg"
)
SWIFT = kw(
    "associatedtype class deinit enum extension fileprivate func import init inout internal let "
    "open operator private protocol public static struct subscript typealias var break case "
    "continue default defer do else fallthrough for guard if in repeat return switch where while "
    "as catch false is nil rethrows super self Self throw throws true try async await some any "
    "String Int Double Bool Array Dictionary"
)
SHELL = kw(
    "if then else elif fi for while until do done case esac function return in local export "
    "readonly declare unset shift source alias echo printf read cd exit set trap"
)
POWERSHELL = kw(
    "begin break catch class continue data define do dynamicparam else elseif end enum exit "
    "filter finally for foreach from function hidden if in param process return static switch "
    "throw trap try until using var while workflow"
)
BATCH = kw(
    "echo set if else goto call exit for in do not exist errorlevel defined off on rem shift "
    "start pushd popd"
)
LUA = kw(
    "and break do else elseif end false for function goto if in local nil not or repeat return "
    "then true until while self"
)
RUBY = kw(
    "alias and begin break case class def defined do else elsif end ensure false for if in "
    "module next nil not or redo rescue retry return self super then true undef unless until "
    "when while yield require attr_accessor puts"
)
SQL = kw(
    "select from where group by order having insert into values update set delete create table "
    "alter drop index join left right inner outer full on as and or not null is in like between "
    "distinct union all case when then else end limit offset primary key foreign references "
    "default unique check exists count sum avg min max varchar int integer text date timestamp"
)
JSON_KW = kw("true false null")
YAML_KW = kw("true false null yes no on off")
CSS = kw("important media supports import keyframes font-face from to and not only")

LANG_TABLE: dict[str, Lang] = {
    "Python": Lang(
        "Python",
        PYTHON,
        line_comments=("#",),
        block_open="",
        block_close="",
        multiline=('"""', "'''"),
        decorator="@",
    ),
    "Java": Lang("Java", JAVA, decorator="@"),
    "PHP": Lang("PHP", PHP, line_comments=("#", "//")),
    "TypeScript": Lang("TypeScript", TS, multiline=("`",), decorator="@"),
    "JavaScript": Lang("JavaScript", TS, multiline=("`",), decorator="@"),
    "ArkTS": Lang("ArkTS", ARKTS, multiline=("`",), decorator="@"),
    "Go": Lang("Go", GO, multiline=("`",), escape=False, types=False),
    "Rust": Lang("Rust", RUST, multiline=(), quotes=('"', "'"), decorator="#"),
    "C": Lang("C", C_FAMILY),
    "Cpp": Lang("C++", C_FAMILY),
    "CSharp": Lang("C#", CSHARP, multiline=()),
    "Kotlin": Lang("Kotlin", KOTLIN, multiline=('"""',), decorator="@"),
    "Swift": Lang("Swift", SWIFT, line_comments=("//",), multiline=('"""',), decorator="@"),
    "Shell": Lang(
        "Shell",
        SHELL,
        line_comments=("#",),
        block_open="",
        block_close="",
        multiline=(),
        types=False,
    ),
    "PowerShell": Lang(
        "PowerShell",
        POWERSHELL,
        line_comments=("#",),
        block_open="<#",
        block_close="#>",
        multiline=(),
        types=False,
    ),
    "Batch": Lang(
        "Batch",
        BATCH,
        line_comments=("rem ", "REM ", "::"),
        block_open="",
        block_close="",
        quotes=('"',),
        types=False,
        case_insensitive=True,
    ),
    "Lua": Lang(
        "Lua",
        LUA,
        line_comments=("--",),
        block_open="--[[",
        block_close="]]",
        multiline=(),
        types=False,
    ),
    "Ruby": Lang(
        "Ruby",
        RUBY,
        line_comments=("#",),
        block_open="=begin",
        block_close="=end",
        multiline=(),
        types=False,
    ),
    "SQL": Lang(
        "SQL",
        SQL,
        line_comments=("--",),
        quotes=("'", '"'),
        multiline=(),
        case_insensitive=True,
        types=False,
    ),
    "JSON": Lang(
        "JSON", JSON_KW, line_comments=(), block_open="", block_close="", quotes=('"',), types=False
    ),
    "YAML": Lang(
        "YAML",
        YAML_KW,
        line_comments=("#",),
        block_open="",
        block_close="",
        multiline=(),
        types=False,
        key_value=True,
    ),
    "TOML": Lang(
        "TOML",
        YAML_KW,
        line_comments=("#",),
        block_open="",
        block_close="",
        multiline=('"""', "'''"),
        types=False,
        key_value=True,
    ),
    "INI": Lang(
        "INI",
        YAML_KW,
        line_comments=("#", ";"),
        block_open="",
        block_close="",
        multiline=(),
        types=False,
        key_value=True,
    ),
    "XML": Lang(
        "XML",
        frozenset(),
        line_comments=(),
        block_open="<!--",
        block_close="-->",
        quotes=('"', "'"),
        markup=True,
        types=False,
    ),
    "HTML": Lang(
        "HTML",
        frozenset(),
        line_comments=(),
        block_open="<!--",
        block_close="-->",
        quotes=('"', "'"),
        markup=True,
        types=False,
    ),
    "CSS": Lang("CSS", CSS, block_open="/*", block_close="*/", quotes=('"', "'"), types=False),
    "Text": Lang(
        "Text",
        frozenset(),
        line_comments=(),
        block_open="",
        block_close="",
        multiline=(),
        quotes=(),
        types=False,
    ),
}

# 后缀 → 语言；一个语言可以有多个后缀
EXTENSIONS: dict[str, tuple] = {
    "Python": (".py", ".pyw", ".pyi"),
    "Java": (".java",),
    "PHP": (".php", ".phtml"),
    "TypeScript": (".ts", ".tsx", ".mts", ".cts"),
    "JavaScript": (".js", ".jsx", ".mjs", ".cjs"),
    "ArkTS": (".ets",),
    "Go": (".go",),
    "Rust": (".rs",),
    "C": (".c", ".h", ".m"),
    "Cpp": (".cpp", ".cc", ".cxx", ".hpp", ".hh", ".hxx"),
    "CSharp": (".cs",),
    "Kotlin": (".kt", ".kts"),
    "Swift": (".swift",),
    "Shell": (".sh", ".bash", ".zsh", ".fish"),
    "PowerShell": (".ps1", ".psm1", ".psd1"),
    "Batch": (".bat", ".cmd"),
    "Lua": (".lua",),
    "Ruby": (".rb",),
    "SQL": (".sql",),
    "JSON": (".json", ".jsonc"),
    "YAML": (".yml", ".yaml"),
    "TOML": (".toml",),
    "INI": (".ini", ".cfg", ".conf", ".properties", ".env"),
    "XML": (".xml", ".xhtml", ".plist", ".xsd"),
    "HTML": (".html", ".htm", ".vue", ".svelte"),
    "CSS": (".css", ".scss", ".less"),
}

LANGS: dict[str, str] = {ext: name for name, exts in EXTENSIONS.items() for ext in exts}

# 兼容旧引用：`KEYWORDS["Python"]` 这类用法还在用
KEYWORDS: dict[str, frozenset] = {name: lang.keywords for name, lang in LANG_TABLE.items()}

CODE_SUFFIXES = frozenset(LANGS)


def lang_spec(name: str) -> Lang:
    return LANG_TABLE.get(name) or LANG_TABLE["Text"]


def language_for(path: Path | str) -> str:
    """按后缀取语言名；不认识的返回 Text（仍可带行号编辑）。"""
    return LANGS.get(Path(path).suffix.lower(), "Text")


def syntax_text_exts() -> set:
    return set(LANGS)


__all__ = [
    "CODE_SUFFIXES",
    "EXTENSIONS",
    "KEYWORDS",
    "LANGS",
    "LANG_TABLE",
    "Lang",
    "lang_spec",
    "language_for",
    "syntax_text_exts",
]
