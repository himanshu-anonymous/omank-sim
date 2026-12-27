import { useDeferredValue, useMemo, useState } from 'react';

import { Flex, Grid, View } from '@geti-ui/ui';

import { $api } from '../../../api/client';
import { SchemaProjectInput } from '../../../api/openapi-spec';
import { NoMatchingProjects } from './no-matching-projects';
import { NoProjects } from './no-projects/no-projects';
import { ProjectActions, type SortDirection } from './project-actions/project-actions';
import { ProjectCard } from './project-card';
import { ProjectsHeading } from './projects-heading/projects-heading';

import classes from './project-list.module.css';

type ProjectsListProps = {
    projects: SchemaProjectInput[];
};

const ProjectsList = ({ projects }: ProjectsListProps) => {
    const [searchQuery, setSearchQuery] = useState<string>('');
    const deferredSearchQuery = useDeferredValue(searchQuery);
    const [sortDirection, setSortDirection] = useState<SortDirection>('desc');

    const filteredProjects = useMemo(
        () =>
            projects.filter((project) => {
                return project.name.toLocaleLowerCase().includes(deferredSearchQuery.toLocaleLowerCase());
            }),
        [deferredSearchQuery, projects]
    );

    const sortedProjects = useMemo(() => {
        return filteredProjects.toSorted((projectA, projectB) => {
            const projectCreatedAtA = projectA.created_at ? new Date(projectA.created_at) : new Date(0);
            const projectUpdatedAtB = projectB.created_at ? new Date(projectB.created_at) : new Date(0);

            return sortDirection === 'desc'
                ? projectUpdatedAtB.getTime() - projectCreatedAtA.getTime()
                : projectCreatedAtA.getTime() - projectUpdatedAtB.getTime();
        });
    }, [filteredProjects, sortDirection]);

    return (
        <View height={'100%'} padding={'size-300'} paddingBottom={0}>
            <Flex
                direction={'column'}
                height='100%'
                maxWidth={'160ch'}
                marginX='auto'
                position={'relative'}
                gap={'size-300'}
            >
                <ProjectsHeading />

                <ProjectActions
                    searchQuery={searchQuery}
                    onSearch={setSearchQuery}
                    projectsCount={sortedProjects.length}
                    totalProjectsCount={projects.length}
                    sortDirection={sortDirection}
                    onSortDirectionChange={setSortDirection}
                />

                {sortedProjects.length === 0 ? (
                    <NoMatchingProjects />
                ) : (
                    <Grid
                        flex={1}
                        minHeight={0}
                        width={'100%'}
                        gap={'size-200'}
                        marginX={'auto'}
                        columns={'repeat(auto-fill, minmax(min(100%, 24rem), 1fr))'}
                        alignItems={'start'}
                        alignContent={'start'}
                        UNSAFE_className={classes.projectsListContainer}
                    >
                        {sortedProjects.map((item) => (
                            <ProjectCard key={item.id} item={item} isActive={false} />
                        ))}
                    </Grid>
                )}
            </Flex>
        </View>
    );
};

export const Projects = () => {
    const { data: projects } = $api.useSuspenseQuery('get', '/api/projects');

    if (projects.length === 0) {
        return <NoProjects />;
    }

    return <ProjectsList projects={projects} />;
};
