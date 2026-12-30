(function () {
  "use strict";

  function escapeHtml(value) {
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  var NIFE_KEYWORDS = {
    using: 1, namespace: 1, public: 1, private: 1, const: 1, struct: 1, enum: 1,
    interface: 1, impl: 1, delegate: 1, operator: 1, extern: 1, export: 1,
    unsafe: 1, mut: 1, "in": 1, ref: 1, return: 1, "if": 1, "else": 1, match: 1,
    "for": 1, "while": 1, "do": 1, break: 1, continue: 1, try: 1, as: 1,
    void: 1, "true": 1, "false": 1
  };
  var NIFE_TYPES = {
    i32: 1, i64: 1, u32: 1, u64: 1, f32: 1, f64: 1, bool: 1, str: 1, buffer: 1
  };
  var NIFE_BUILTINS = {
    Args: 1, Str: 1, Buffer: 1, Console: 1, File: 1, F32: 1, F64: 1, U32: 1, U64: 1
  };
  var JS_KEYWORDS = {
    var: 1, let: 1, const: 1, function: 1, return: 1, "if": 1, "else": 1, "for": 1,
    "while": 1, "new": 1, "this": 1, "typeof": 1, "try": 1, catch: 1, "throw": 1,
    "true": 1, "false": 1, "null": 1, undefined: 1, "class": 1, import: 1, export: 1,
    default: 1, from: 1, async: 1, await: 1, window: 1, document: 1
  };
  var CS_KEYWORDS = {
    using: 1, namespace: 1, "public": 1, "private": 1, "static": 1, "class": 1,
    "struct": 1, "const": 1, "return": 1, "new": 1, "void": 1, "int": 1, "float": 1,
    "string": 1, "bool": 1, "true": 1, "false": 1, "null": 1, "this": 1, "if": 1,
    "else": 1, "for": 1, "foreach": 1, "while": 1, "extern": 1, "in": 1, "out": 1
  };
  var C_KEYWORDS = {
    "if": 1, "else": 1, "for": 1, "while": 1, "return": 1, "struct": 1, "typedef": 1,
    "static": 1, "const": 1, "void": 1, "int": 1, "float": 1, "double": 1, "char": 1,
    "unsigned": 1, "signed": 1, "long": 1, "short": 1, "uint32_t": 1, "uint64_t": 1,
    "int32_t": 1, "float32_t": 1, "layout": 1, "uniform": 1, "in": 1, "out": 1, "void": 1
  };
  var SH_KEYWORDS = {
    cmake: 1, python3: 1, nifec: 1, dotnet: 1, brew: 1, scoop: 1, nix: 1, ctest: 1,
    git: 1, echo: 1, export: 1, cd: 1, curl: 1, tar: 1, sudo: 1, apt: 1
  };

  function tokenizeNife(source) {
    var pattern = /(\/\/[^\n]*|\/\*[\s\S]*?\*\/)|("(?:\\.|[^"\\\n])*")|(0x[0-9a-fA-F]+|\b\d[\d_]*(?:\.\d[\d_]*)?(?:[eE][+-]?\d+)?\b)|([A-Za-z_][A-Za-z0-9_]*)|([+\-*\/%=!<>&|^~?]+)/g;
    var output = "";
    var last = 0;
    var match;
    while ((match = pattern.exec(source))) {
      output += escapeHtml(source.slice(last, match.index));
      if (match[1]) {
        output += '<span class="tok-com">' + escapeHtml(match[1]) + "</span>";
      } else if (match[2]) {
        output += '<span class="tok-str">' + escapeHtml(match[2]) + "</span>";
      } else if (match[3]) {
        output += '<span class="tok-num">' + escapeHtml(match[3]) + "</span>";
      } else if (match[4]) {
        var word = match[4];
        var rest = source.slice(pattern.lastIndex);
        var cls = "";
        if (NIFE_KEYWORDS[word]) {
          cls = "tok-kw";
        } else if (NIFE_TYPES[word] || NIFE_BUILTINS[word]) {
          cls = "tok-type";
        } else if (/^\s*\(/.test(rest)) {
          cls = "tok-fn";
        }
        output += cls ? '<span class="' + cls + '">' + escapeHtml(word) + "</span>" : escapeHtml(word);
      } else if (match[5]) {
        output += '<span class="tok-op">' + escapeHtml(match[5]) + "</span>";
      }
      last = pattern.lastIndex;
    }
    output += escapeHtml(source.slice(last));
    return output;
  }

  function tokenizeGeneric(source, language) {
    var keywords = {};
    var options = { comment: "//", block: true, preprocessor: false };
    if (language === "js" || language === "javascript") {
      keywords = JS_KEYWORDS;
    } else if (language === "cs" || language === "csharp" || language === "c#") {
      keywords = CS_KEYWORDS;
    } else if (language === "c" || language === "cpp" || language === "c++" || language === "glsl") {
      keywords = C_KEYWORDS;
      options.preprocessor = true;
    } else if (language === "sh" || language === "bash" || language === "shell" || language === "console" || language === "bat" || language === "batch") {
      keywords = SH_KEYWORDS;
      options.comment = "#";
      options.block = false;
    } else if (language === "powershell" || language === "ps1") {
      keywords = SH_KEYWORDS;
      options.comment = "#";
      options.block = false;
    } else if (language === "json") {
      keywords = { "true": 1, "false": 1, "null": 1 };
      options.comment = "";
      options.block = false;
    }
    if (language === "text" || language === "plain" || language === "txt") {
      return escapeHtml(source);
    }
    if (language === "python" || language === "py") {
      keywords = { "def": 1, "return": 1, "import": 1, "from": 1, "if": 1, "else": 1, "for": 1, "in": 1, "while": 1, "class": 1, "True": 1, "False": 1, "None": 1, "with": 1, "as": 1, "try": 1, "except": 1 };
      options.comment = "#";
      options.block = false;
    }
    var output = "";
    var pattern;
    if (language === "bat" || language === "batch") {
      pattern = /(::[^\n]*|\bREM\b[^\n]*)|("(?:\\.|[^"\\])*")|(%[A-Za-z_][A-Za-z0-9_]*%)|(\b\d+(?:\.\d+)?\b)|([A-Za-z_][A-Za-z0-9_-]*)|([|&;<>]+)/g;
    } else if (language === "sh" || language === "bash" || language === "shell" || language === "console" || language === "powershell" || language === "ps1" || language === "python" || language === "py") {
      pattern = /(# [^\n]*|#[^\n]*)|("(?:\\.|[^"\\])*"|'[^']*')|(\$[A-Za-z_][A-Za-z0-9_]*|\$\{[^}]+\})|(\b\d+(?:\.\d+)?\b)|([A-Za-z_][A-Za-z0-9_-]*)|([|&;<>]+)/g;
    } else if (language === "json") {
      pattern = /("(?:\\.|[^"\\])*"(?=\s*:))|("(?:\\.|[^"\\])*")|(-?\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b)|(\b(?:true|false|null)\b)/g;
    } else {
      pattern = /(\/\/[^\n]*|\/\*[\s\S]*?\*\/)|("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|(^[ \t]*#[^\n]*)|(\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b)|([A-Za-z_][A-Za-z0-9_]*)|([{}()[\];,.:=+\-*\/%<>!&|?]+)/gm;
    }
    var last = 0;
    var match;
    while ((match = pattern.exec(source))) {
      output += escapeHtml(source.slice(last, match.index));
      if (language === "json") {
        if (match[1]) {
          output += '<span class="tok-type">' + escapeHtml(match[1]) + "</span>";
        } else if (match[2]) {
          output += '<span class="tok-str">' + escapeHtml(match[2]) + "</span>";
        } else if (match[3]) {
          output += '<span class="tok-num">' + escapeHtml(match[3]) + "</span>";
        } else {
          output += '<span class="tok-kw">' + escapeHtml(match[4]) + "</span>";
        }
      } else if (language === "sh" || language === "bash" || language === "shell" || language === "console" || language === "powershell" || language === "ps1" || language === "python" || language === "py" || language === "bat" || language === "batch") {
        if (match[1]) {
          output += '<span class="tok-com">' + escapeHtml(match[1]) + "</span>";
        } else if (match[2]) {
          output += '<span class="tok-str">' + escapeHtml(match[2]) + "</span>";
        } else if (match[3]) {
          output += '<span class="tok-op">' + escapeHtml(match[3]) + "</span>";
        } else if (match[4]) {
          output += '<span class="tok-num">' + escapeHtml(match[4]) + "</span>";
        } else if (match[5]) {
          var cmd = match[5];
          var cls = keywords[cmd] ? "tok-kw" : "";
          output += cls ? '<span class="' + cls + '">' + escapeHtml(cmd) + "</span>" : escapeHtml(cmd);
        } else {
          output += '<span class="tok-op">' + escapeHtml(match[6]) + "</span>";
        }
      } else {
        if (match[1]) {
          output += '<span class="tok-com">' + escapeHtml(match[1]) + "</span>";
        } else if (match[2]) {
          output += '<span class="tok-str">' + escapeHtml(match[2]) + "</span>";
        } else if (match[3]) {
          output += '<span class="tok-kw">' + escapeHtml(match[3]) + "</span>";
        } else if (match[4]) {
          output += '<span class="tok-num">' + escapeHtml(match[4]) + "</span>";
        } else if (match[5]) {
          var word = match[5];
          var rest = source.slice(pattern.lastIndex);
          var kind = "";
          if (keywords[word]) {
            kind = "tok-kw";
          } else if (language === "cs" || language === "csharp" || language === "c#") {
            if (/^\s*\(/.test(rest) && !keywords[word]) {
              kind = "tok-fn";
            }
          } else if (/^\s*\(/.test(rest)) {
            kind = "tok-fn";
          }
          output += kind ? '<span class="' + kind + '">' + escapeHtml(word) + "</span>" : escapeHtml(word);
        } else if (match[6]) {
          output += '<span class="tok-op">' + escapeHtml(match[6]) + "</span>";
        }
      }
      last = pattern.lastIndex;
    }
    output += escapeHtml(source.slice(last));
    return output;
  }

  function highlightBlock(code) {
    var classes = Array.prototype.slice.call(code.classList);
    var language = "";
    classes.forEach(function (cls) {
      if (cls.indexOf("language-") === 0) {
        language = cls.slice(9).toLowerCase();
      }
    });
    if (!language) {
      return;
    }
    var source = code.textContent || "";
    if (language === "nife") {
      code.innerHTML = tokenizeNife(source);
    } else if (language === "sh" || language === "bash" || language === "shell" || language === "console" || language === "bat" || language === "batch" || language === "c" || language === "cpp" || language === "c++" || language === "csharp" || language === "cs" || language === "c#" || language === "js" || language === "javascript" || language === "json" || language === "text" || language === "plain" || language === "glsl" || language === "powershell" || language === "ps1" || language === "python" || language === "py") {
      code.innerHTML = tokenizeGeneric(source, language);
    }
  }

  function highlightAll(root) {
    var scope = root || document;
    Array.prototype.forEach.call(
      scope.querySelectorAll("pre code[class*='language-']"),
      highlightBlock
    );
  }

  window.NifeSyntax = {
    escapeHtml: escapeHtml,
    tokenizeNife: tokenizeNife,
    tokenizeGeneric: tokenizeGeneric,
    highlightBlock: highlightBlock,
    highlightAll: highlightAll
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", function () {
      highlightAll(document);
    });
  } else {
    highlightAll(document);
  }
})();
