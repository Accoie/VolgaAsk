namespace VolgaAsk;

public sealed record ParagraphEdit(
    int Paragraph,
    int Start,
    int End,
    string? Component,
    string Text = "",
    bool DeleteParagraph = false);