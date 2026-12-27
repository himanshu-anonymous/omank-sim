import { Button, Flex, Heading, Text, View } from '@geti-ui/ui';

import { ProjectsHeading } from '../projects-heading/projects-heading';
import { ReactComponent as RobotIllustration } from './../../../../assets/illustrations/no-tests.svg';
import { CreateProject } from './create-project';

import classes from './no-projects.module.css';

export const NoProjects = () => {
    return (
        <Flex justifyContent={'center'}>
            <Flex
                direction={'column'}
                alignItems={'center'}
                gap={'size-400'}
                position={'relative'}
                marginY={'size-500'}
            >
                <ProjectsHeading />
                <View width={'min(100%, 44rem)'} padding={'size-500'} UNSAFE_className={classes.createProjectCard}>
                    <Flex direction={'column'} alignItems={'center'} justifyContent={'center'} gap={'size-200'}>
                        <RobotIllustration aria-hidden='true' />
                        <Heading UNSAFE_className={classes.createProjectTitle}>Create your first project</Heading>
                        <Text UNSAFE_className={classes.createProjectText}>
                            A project groups your robots, cameras, datasets and models. Connect a robot, record
                            demonstrations, train a policy and run it, all in one place.
                        </Text>
                        <CreateProject trigger={<Button variant={'accent'}>Create new project</Button>} />
                    </Flex>
                </View>
            </Flex>
        </Flex>
    );
};
