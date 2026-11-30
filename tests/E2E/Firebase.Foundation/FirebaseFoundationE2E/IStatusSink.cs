namespace FirebaseFoundationE2E;

/// <summary>Where a host app shows test progress; the test logic needs nothing else from its host.</summary>
public interface IStatusSink
{
    Task AppendLineAsync(string line);
}
