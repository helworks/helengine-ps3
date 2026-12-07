using System.Runtime.InteropServices;

namespace helengine.ps3.builder;

/// <summary>Resolves the PS3 translator's packaged library and retains its Mac process reference.</summary>
internal sealed class Ps3ShaderNativeLibraries {
    /// <summary>Uses the backend assembly's package and the host loader for production translation.</summary>
    internal static readonly Ps3ShaderNativeLibraries Shared = new(
        OperatingSystem.IsMacOS(), ResolvePackagedLibrary, NativeLibrary.Load);

    /// <summary>Resolves the exact package library before translation rather than searching system directories.</summary>
    readonly Func<string> ResolveLibrary;

    /// <summary>
    /// Retains one Mac loader reference until process exit because SPIRV-Cross registers native exit
    /// destructors. This handle is deliberately never freed; each translation still destroys its context
    /// and disposes its independent Silk loader reference. The supported builder loader is non-collectible.
    /// </summary>
    readonly Lazy<IntPtr> MacSpirvCrossReference;

    /// <summary>Initializes loader dependencies without loading a native library before translation is needed.</summary>
    /// <param name="retainForProcess">Whether this host requires an extra reference through process teardown.</param>
    /// <param name="resolveLibrary">Resolves the exact package path or reports a missing dependency.</param>
    /// <param name="loadLibrary">Acquires the additional native loader reference.</param>
    internal Ps3ShaderNativeLibraries(bool retainForProcess, Func<string> resolveLibrary, Func<string, IntPtr> loadLibrary) {
        ResolveLibrary = resolveLibrary ?? throw new ArgumentNullException(nameof(resolveLibrary));
        ArgumentNullException.ThrowIfNull(loadLibrary);
        if (retainForProcess) {
            MacSpirvCrossReference = new(() => loadLibrary(ResolveLibrary()), LazyThreadSafetyMode.ExecutionAndPublication);
        }
    }

    /// <summary>Gets the package library used by each independently disposed Silk API instance.</summary>
    internal string SpirvCross {
        get {
            string library = ResolveLibrary();
            if (MacSpirvCrossReference != null) _ = MacSpirvCrossReference.Value;
            return library;
        }
    }

    /// <summary>Preserves the existing explicit error for a library missing beside the registered PS3 builder.</summary>
    /// <returns>The existing host-specific package path after confirming the file exists.</returns>
    static string ResolvePackagedLibrary() {
        string library = Ps3ShaderSourceCompiler.ResolveSpirvCrossLibraryPath(typeof(Ps3ShaderSourceCompiler).Assembly.Location);
        if (!File.Exists(library)) throw new FileNotFoundException("Packaged SPIRV-Cross library is missing.", library);
        return library;
    }
}
