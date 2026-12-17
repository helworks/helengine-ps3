"""Retain the generated Harness project and its managed references for the local PS3 loop."""
import argparse
from pathlib import Path
import shutil
import xml.etree.ElementTree as ET

from retain import sha, lease
from stage import MANAGED


def save(profile, output):
    """Create a new standalone project from CLI references without editing the generated project."""
    profile = profile.resolve(strict=True)
    if not profile.is_relative_to(lease()):
        raise ValueError('expected generated CLI project inside the private lease')
    project = profile/'build-graph/code-projects/Harness/Harness.csproj'
    original = ET.parse(project)
    root = ET.Element('Project', Sdk='Microsoft.NET.Sdk')
    props = ET.SubElement(root,'PropertyGroup')
    for prop in original.find('PropertyGroup'):
        if prop.tag != 'BaseIntermediateOutputPath':
            ET.SubElement(props, prop.tag, prop.attrib).text = prop.text
    ET.SubElement(props, 'BaseIntermediateOutputPath').text = 'obj\\'
    refs = ET.SubElement(root, 'ItemGroup')
    references = output/'references'
    references.mkdir(parents=True,exist_ok=True)
    for item in original.findall('ItemGroup/Reference'):
        path = Path(item.attrib['HintPath']).resolve(strict=True)
        target = references/path.name
        if not target.exists():
            shutil.copyfile(path, target)
        if sha(path) != sha(target):
            raise ValueError('ambiguous managed reference')
        ET.SubElement(refs, 'Reference', Include=item.attrib['Include'], HintPath=str(Path('references')/path.name))
    group = ET.SubElement(root, 'ItemGroup')
    for name in ('GlobalUsings.g.cs', 'HarnessSceneComponent.cs', 'HarnessState.cs'):
        ET.SubElement(group, 'Compile', Include=str(Path('sources')/name))
    ET.indent(root)
    ET.ElementTree(root).write(output/'Harness.csproj', encoding='utf-8')
    shutil.copyfile(project.with_name('GlobalUsings.g.cs'), output/'GlobalUsings.g.cs')
    command, *_ = [line for line in (profile/'build-graph/logs/generated-core-regeneration.log').read_text().splitlines()
                   if ' process-command ' in line and ' --platform ps3 ' in line]
    options = ['runtime-specialization=ps3-loose-files', 'include-project-defined-preprocessor-symbols=true']
    for option in command.split(' --set ')[1:]:
        if option.startswith('include-project-defined-preprocessor-symbols='):
            continue
        if option.startswith('"'):
            option = option[1:-1].replace('\\"', '"')
        options.append(option)
    (output/'options.txt').write_text('\n'.join(options)+'\n', encoding='utf8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('profile', type=Path)
    save(parser.parse_args().profile, MANAGED)
