import { EditorState, Compartment } from '@codemirror/state';
import { EditorView, keymap, lineNumbers, highlightActiveLine, highlightActiveLineGutter, drawSelection } from '@codemirror/view';
import { defaultKeymap, history, historyKeymap, indentWithTab } from '@codemirror/commands';
import { javascript } from '@codemirror/lang-javascript';
import { bracketMatching, indentOnInput, syntaxHighlighting, HighlightStyle } from '@codemirror/language';
import { closeBrackets, closeBracketsKeymap } from '@codemirror/autocomplete';
import { tags as t } from '@lezer/highlight';

// رنگ‌ها با تصویر طراحی هماهنگ است
const highlight = HighlightStyle.define([
  { tag: [t.keyword, t.controlKeyword, t.moduleKeyword, t.operatorKeyword, t.definitionKeyword], color: '#c792ea' },
  { tag: [t.function(t.variableName), t.function(t.propertyName), t.definition(t.function(t.variableName))], color: '#82aaff' },
  { tag: [t.number, t.bool, t.null, t.atom], color: '#f78c6c' },
  { tag: [t.string, t.special(t.string), t.regexp], color: '#c3e88d' },
  { tag: [t.comment, t.lineComment, t.blockComment], color: '#9593bd', fontStyle: 'italic' },
  { tag: [t.propertyName, t.attributeName], color: '#7fdbca' },
  { tag: [t.className, t.typeName], color: '#ffcb6b' },
  { tag: [t.operator, t.punctuation, t.bracket], color: '#a8a6c9' },
  { tag: t.invalid, color: '#ff7a7a' },
]);

const theme = EditorView.theme({
  '&': { color: '#f6f1e7', backgroundColor: 'transparent', fontSize: '14.5px' },
  '&.cm-focused': { outline: 'none' },
  '.cm-scroller': { fontFamily: "var(--gm-font-code, 'JetBrains Mono', monospace)", lineHeight: '1.75', minHeight: '220px' },
  '.cm-content': { caretColor: '#ff8a5c', padding: '14px 0' },
  '.cm-cursor, .cm-dropCursor': { borderLeftColor: '#ff8a5c' },
  '.cm-gutters': { backgroundColor: 'transparent', color: '#5c5b85', border: 'none' },
  '.cm-activeLine': { backgroundColor: 'rgba(255,255,255,0.03)' },
  '.cm-activeLineGutter': { backgroundColor: 'transparent', color: '#a8a6c9' },
  '&.cm-focused .cm-selectionBackground, .cm-selectionBackground, ::selection': { backgroundColor: 'rgba(255,138,92,0.25)' },
  '.cm-matchingBracket': { backgroundColor: 'rgba(94,234,212,0.2)', outline: 'none' },
}, { dark: true });

function createEditor(parent, options) {
  options = options || {};
  const readOnly = new Compartment();
  const runKey = {
    key: 'Mod-Enter',
    preventDefault: true,
    run: function () { if (options.onRun) options.onRun(); return true; },
  };
  const view = new EditorView({
    parent: parent,
    state: EditorState.create({
      doc: options.doc || '',
      extensions: [
        lineNumbers(), highlightActiveLine(), highlightActiveLineGutter(), drawSelection(),
        history(), indentOnInput(), bracketMatching(), closeBrackets(),
        javascript(), syntaxHighlighting(highlight), theme,
        keymap.of([runKey, ...closeBracketsKeymap, ...defaultKeymap, ...historyKeymap, indentWithTab]),
        EditorView.contentAttributes.of({ 'aria-label': 'ویرایشگر کد جاوااسکریپت', spellcheck: 'false', autocapitalize: 'off', autocorrect: 'off' }),
        readOnly.of(EditorState.readOnly.of(false)),
        EditorView.updateListener.of(function (update) {
          if (update.docChanged && options.onChange) options.onChange(update.state.doc.toString());
        }),
      ],
    }),
  });
  return {
    getValue: function () { return view.state.doc.toString(); },
    setValue: function (text) {
      view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: text } });
    },
    focus: function () { view.focus(); },
    destroy: function () { view.destroy(); },
    setReadOnly: function (flag) {
      view.dispatch({ effects: readOnly.reconfigure(EditorState.readOnly.of(!!flag)) });
    },
  };
}

window.PXEditor = { create: createEditor };
