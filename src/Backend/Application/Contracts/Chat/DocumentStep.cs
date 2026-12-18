namespace VolgaAsk;

public record DocumentStep(string Answer, DocumentSession Session, DialogState State, GeneratedFile? File, string[]? RequestedKeys = null);