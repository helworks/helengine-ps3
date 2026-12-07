using helengine.ps3.builder;

namespace helengine.ps3.builder.tests;

/// <summary>Checks the PS3 Mac loader reference independently of per-compilation native contexts.</summary>
public sealed class Ps3ShaderNativeLibrariesTests {
    /// <summary>Retains exactly the resolved package library once, including concurrent callers.</summary>
    [Fact]
    public void MacLibrary_WhenRequestedConcurrently_LoadsOneAdditionalReference() {
        const string libraryPath = "/private/tmp/helengine/ps3/package/runtimes/osx-arm64/native/libspirv-cross.dylib";
        int loads = 0;
        Ps3ShaderNativeLibraries libraries = new(true, () => libraryPath, path => {
            Assert.Equal(libraryPath, path);
            Interlocked.Increment(ref loads);
            return new IntPtr(123);
        });

        Assert.Equal(0, loads);
        Parallel.For(0, 32, _ => Assert.Equal(libraryPath, libraries.SpirvCross));

        Assert.Equal(1, loads);
        Assert.Equal(libraryPath, libraries.SpirvCross);
        Assert.Equal(1, loads);
    }

    /// <summary>Leaves the existing per-compilation loader lifetime unchanged on non-Mac hosts.</summary>
    [Fact]
    public void OtherHosts_WhenResolvingLibrary_DoNotAcquireAnAdditionalReference() {
        const string libraryPath = "packaged/spirv-cross.dll";
        Ps3ShaderNativeLibraries libraries = new(false, () => libraryPath,
            _ => throw new InvalidOperationException("A non-Mac host must not retain the module."));

        Assert.Equal(libraryPath, libraries.SpirvCross);
        Assert.Equal(libraryPath, libraries.SpirvCross);
    }

    /// <summary>Propagates a retained-reference load failure and never returns an unretained Mac library path.</summary>
    [Fact]
    public void MacLibrary_WhenNativeLoadFails_PreservesFailureWithoutRetrying() {
        DllNotFoundException failure = new("PS3 packaged SPIRV-Cross could not load.");
        int loads = 0;
        Ps3ShaderNativeLibraries libraries = new(true, () => "packaged/libspirv-cross.dylib", _ => {
            loads++;
            throw failure;
        });

        Assert.Same(failure, Assert.Throws<DllNotFoundException>(() => { _ = libraries.SpirvCross; }));
        Assert.Same(failure, Assert.Throws<DllNotFoundException>(() => { _ = libraries.SpirvCross; }));
        Assert.Equal(1, loads);
    }
}
