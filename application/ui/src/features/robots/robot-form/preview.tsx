import { Content, Flex, Heading, IllustratedMessage, Text, View } from '@geti-ui/ui';

import { RobotViewer } from '../controller/robot-viewer';
import { ReactComponent as RobotIllustration } from './../../../assets/illustrations/no-tests.svg';
import { useRobotForm } from './provider';

const EmptyPreview = () => {
    return (
        <IllustratedMessage>
            <RobotIllustration />

            <Flex direction='column' gap='size-200'>
                <Content>
                    <Text>
                        Choose the robot you&apos;d like to add using the form on the left. After connecting the robot,
                        the preview will appear here.
                    </Text>
                </Content>
                <Heading>Set up your new robot</Heading>
            </Flex>
        </IllustratedMessage>
    );
};

export const Preview = () => {
    const { activeType } = useRobotForm();

    return (
        <View backgroundColor={'gray-50'} height={'100%'}>
            {activeType != null ? <RobotViewer robot={{ type: activeType }} /> : <EmptyPreview />}
        </View>
    );
};
